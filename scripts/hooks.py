#!/usr/bin/env python3
r"""Inventário e auditoria dos hooks que disparam numa sessão deste projeto.

Um hook roda no Claude Code, não no modelo. Hook que não disparou nunca foi culpa do
modelo, e hook quebrado falha calado: o Claude Code registra o erro e segue. Este
script é a parte da auditoria que não depende de lembrar.

    python3 <scripts>/hooks.py --validar     # o doctor chama; linha "  !" é problema
    python3 <scripts>/hooks.py               # inventário completo, um hook por linha

Camadas lidas, na ordem em que o Claude Code soma:
    projeto        .claude/settings.json            (versionado, viaja com o projeto)
    projeto-local  .claude/settings.local.json      (só desta máquina)
    usuário        ~/.claude/settings.json          (só desta máquina)
    plugin:<nome>  hooks/hooks.json de cada plugin habilitado e instalado aqui
    aninhado       <ai_dir>/*/.claude/settings.json       (NÃO carrega na sessão da raiz)

Problema ("  !", conta no doctor) só nas camadas do projeto: é o que se corrige aqui.
Usuário e plugin saem como aviso ("  ~"): valem só nesta máquina, mas disparam aqui.

O que cada checagem pega, e o incidente que a justifica:
    órfão       script citado que não existe — o hook dispara e erra toda vez
    frio        script que a pasta sincronizada não entrega em 8 s — a ferramenta espera até o
                timeout em toda chamada (guard-gerado.sh da Ride and Smile, 08/10/2026)
    sintaxe     .sh que não passa em `bash -n`, .py que não compila
    aspas       $CLAUDE_PROJECT_DIR sem aspas — o caminho tem espaço ("pasta com espaço
                compartilhados") e parte em dois
    /Users/     caminho fixo de máquina — o projeto roda com usuários macOS diferentes
    evento      nome de evento que o Claude Code não conhece nunca dispara
    matcher     regex inválida, ou nome de ferramenta que não existe
    duplicado   o mesmo script no mesmo evento duas vezes — paga duas vezes
    esquecido   guard-*.sh na pasta de scripts sem registro em nenhuma camada
Custo (informativo): o que dispara em toda mensagem ou em ferramenta frequente, e a
espera de pior caso de um Write/Edit somando os timeouts.

Só biblioteca padrão, compatível com o python3 do sistema (3.9). Sai 0 em --validar
mesmo com problema (quem conta é o doctor).
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
FRIO_S = 8  # leitura acima disso é arquivo frio da nuvem, não arquivo grande


sys.path.insert(0, AQUI)
import harness_config

CFG = harness_config.carregar()


def achar_raiz() -> str:
    """Raiz do projeto, pela configuração do harness (PROJETO_RAIZ, ver harness_config.py)."""
    return str(CFG.raiz)


RAIZ = os.environ.get("HOOKS_RAIZ") or achar_raiz()
HOME = os.path.expanduser("~")

# Eventos documentados do Claude Code. Nome fora daqui nunca dispara.
EVENTOS = {
    "PreToolUse", "PostToolUse", "PostToolUseFailure", "PermissionRequest",
    "UserPromptSubmit", "Notification", "Stop", "SubagentStart", "SubagentStop",
    "PreCompact", "PostCompact", "SessionStart", "SessionEnd", "Setup",
}
EVENTOS_DE_FERRAMENTA = {"PreToolUse", "PostToolUse", "PostToolUseFailure", "PermissionRequest"}
FERRAMENTAS = {
    "Bash", "Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "Glob", "Grep",
    "WebFetch", "WebSearch", "Skill", "Agent", "Task", "TodoWrite", "ExitPlanMode",
    "EnterPlanMode", "AskUserQuestion", "ToolSearch", "LSP", "KillShell", "BashOutput",
}
FONTES_DE_SESSAO = {"startup", "resume", "clear", "compact"}
FREQUENTES = {"Read", "Grep", "Glob", "Bash"}
TIMEOUT_PADRAO = 60  # segundos, quando o hook não declara


class _Estouro(Exception):
    pass


def _alarme(_s, _f):
    raise _Estouro()


def ler(caminho: str, segundos: int = FRIO_S):
    """Devolve (texto, estado) com estado em ok|ausente|frio|erro. Arquivo frio do nuvem
    trava read() sem prazo; o alarme corta e o chamador relata em vez de pendurar o doctor."""
    if not os.path.exists(caminho):
        return None, "ausente"
    antigo = signal.signal(signal.SIGALRM, _alarme)
    signal.alarm(segundos)
    try:
        with open(caminho, "rb") as f:
            return f.read().decode("utf-8", "replace"), "ok"
    except _Estouro:
        return None, "frio"
    except OSError as e:
        return None, "frio" if "timed out" in str(e).lower() else "erro"
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, antigo)


def rel(caminho: str) -> str:
    if caminho.startswith(RAIZ + os.sep):
        return caminho[len(RAIZ) + 1:]
    if caminho.startswith(HOME + os.sep):
        return "~/" + caminho[len(HOME) + 1:]
    return caminho


# ---------------------------------------------------------------- coleta

def hooks_do_json(dados: dict, camada: str, origem: str, plugin_raiz: str = ""):
    """Achata {"hooks": {Evento: [{matcher, hooks: [...]}]}} em uma lista de dicts."""
    saida = []
    for evento, grupos in (dados.get("hooks") or {}).items():
        if not isinstance(grupos, list):
            continue
        for g in grupos:
            matcher = (g.get("matcher") or "") if isinstance(g, dict) else ""
            for h in (g.get("hooks") or []) if isinstance(g, dict) else []:
                cmd = h.get("command", "") if isinstance(h, dict) else ""
                args = h.get("args") if isinstance(h, dict) else None
                if isinstance(args, list):
                    cmd = " ".join([cmd] + [str(a) for a in args])
                saida.append({
                    "camada": camada, "origem": origem, "evento": evento, "matcher": matcher,
                    "tipo": h.get("type", "command") if isinstance(h, dict) else "?",
                    "comando": cmd, "timeout": h.get("timeout") if isinstance(h, dict) else None,
                    "plugin_raiz": plugin_raiz,
                })
    return saida


def carregar_settings(caminho: str, camada: str, falhas: list):
    texto, estado = ler(caminho)
    if estado == "ausente":
        return None, []
    if estado != "ok":
        falhas.append((camada, f"{rel(caminho)} — leitura {estado}: as regras desta camada não foram conferidas"))
        return None, []
    try:
        dados = json.loads(texto)
    except ValueError as e:
        falhas.append((camada, f"{rel(caminho)} — JSON inválido ({e}): o Claude Code ignora o arquivo inteiro"))
        return None, []
    return dados, hooks_do_json(dados, camada, rel(caminho))


def plugins_ativos(habilitados: dict):
    """Plugins habilitados nas settings E instalados nesta máquina para este projeto."""
    reg = os.path.join(HOME, ".claude", "plugins", "installed_plugins.json")
    texto, estado = ler(reg)
    if estado != "ok":
        return [], []
    try:
        instalados = json.loads(texto).get("plugins", {})
    except ValueError:
        return [], []
    ativos, ausentes = [], []
    for nome, ligado in habilitados.items():
        if not ligado:
            continue
        caminho = ""
        for inst in instalados.get(nome, []):
            escopo = inst.get("scope")
            if escopo == "user" or os.path.normpath(inst.get("projectPath", "")) == os.path.normpath(RAIZ):
                caminho = inst.get("installPath", "")
                break
        (ativos if caminho else ausentes).append((nome, caminho))
    return ativos, ausentes


# ---------------------------------------------------------------- análise

RE_CAMINHO = re.compile(
    r'"?(\$\{?CLAUDE_PROJECT_DIR\}?|\$\{?HOME\}?|\$\{?CLAUDE_PLUGIN_ROOT\}?|~)(/[^"\'\s;|&)]+)"?'
    r'|(?<![\w$/.-])(/(?:Users|Volumes|usr|opt|private)/[^"\'\s;|&)]+)'
)
EXTENSOES_SCRIPT = (".sh", ".py", ".js", ".cmd", ".mjs", ".ts")


def caminhos_do_comando(h: dict):
    """Arquivos de script citados no comando, já resolvidos."""
    achados = []
    for m in RE_CAMINHO.finditer(h["comando"]):
        var, resto, absoluto = m.group(1), m.group(2), m.group(3)
        if absoluto:
            cru, alvo = absoluto, absoluto
        else:
            base = {"CLAUDE_PROJECT_DIR": RAIZ, "HOME": HOME, "~": HOME,
                    "CLAUDE_PLUGIN_ROOT": h["plugin_raiz"]}[var.strip("${}") or "~"]
            cru, alvo = var + resto, (base + resto) if base else ""
        if alvo and alvo.endswith(EXTENSOES_SCRIPT):
            achados.append((cru, alvo))
    return achados


def ferramentas_do_matcher(matcher: str):
    """Conjunto de ferramentas conhecidas que o matcher alcança; None = todas."""
    if matcher in ("", "*"):
        return None
    try:
        rx = re.compile(matcher)
    except re.error:
        return set()
    return {f for f in FERRAMENTAS if rx.fullmatch(f)}


def classe_de_custo(h: dict) -> str:
    ev = h["evento"]
    if ev == "UserPromptSubmit":
        return "toda mensagem"
    if ev in EVENTOS_DE_FERRAMENTA:
        alvo = ferramentas_do_matcher(h["matcher"])
        if alvo is None:
            return "toda ferramenta"
        if alvo & FREQUENTES:
            return "ferramenta frequente (" + "|".join(sorted(alvo & FREQUENTES)) + ")"
    return ""


def checar_sintaxe(alvo: str):
    """'' se ok; senão a primeira linha do erro. Só lê arquivo já confirmado quente."""
    try:
        if alvo.endswith(".sh"):
            r = subprocess.run(["bash", "-n", alvo], capture_output=True, text=True, timeout=FRIO_S)
            erro = (r.stderr.strip().splitlines() or ["erro"])[0]
            return "" if r.returncode == 0 else erro.replace(alvo + ": ", "")
        if alvo.endswith(".py"):
            texto, _ = ler(alvo)
            compile(texto or "", alvo, "exec")
    except subprocess.TimeoutExpired:
        return "bash -n estourou o prazo"
    except SyntaxError as e:
        return f"linha {e.lineno}: {e.msg}"
    return ""


def nome_curto(h: dict) -> str:
    alvos = caminhos_do_comando(h)
    if alvos:
        return os.path.basename(alvos[-1][1])
    c = h["comando"].strip()
    return (c[:57] + "...") if len(c) > 60 else c


def auditar():
    falhas_leitura = []
    todos = []
    habilitados = {}
    for arq, camada in ((".claude/settings.json", "projeto"), (".claude/settings.local.json", "projeto-local")):
        dados, hs = carregar_settings(os.path.join(RAIZ, arq), camada, falhas_leitura)
        todos += hs
        if dados:
            habilitados.update(dados.get("enabledPlugins") or {})
    dados_u, hs = carregar_settings(os.path.join(HOME, ".claude", "settings.json"), "usuário", falhas_leitura)
    todos += hs
    if dados_u:
        for k, v in (dados_u.get("enabledPlugins") or {}).items():
            habilitados.setdefault(k, v)
    ativos, sem_instalar = plugins_ativos(habilitados)
    for nome, raiz_plugin in ativos:
        cam = os.path.join(raiz_plugin, "hooks", "hooks.json")
        texto, estado = ler(cam)
        if estado == "ok":
            try:
                todos += hooks_do_json(json.loads(texto), "plugin:" + nome.split("@")[0], rel(cam), raiz_plugin)
            except ValueError:
                falhas_leitura.append(("plugin", f"{rel(cam)} — JSON inválido"))
    aninhados = []
    ai = str(CFG.p("ai_dir"))
    for sub in sorted(os.listdir(ai)) if os.path.isdir(ai) else []:
        for arq in ("settings.json", "settings.local.json"):
            cam = os.path.join(ai, sub, ".claude", arq)
            if os.path.exists(cam):
                _, hs = carregar_settings(cam, "aninhado", falhas_leitura)
                aninhados.append((rel(cam), len(hs)))
    return todos, falhas_leitura, aninhados, sem_instalar


def problemas_de(todos, falhas_leitura):
    """Lista de (camada, mensagem). Camada decide se é problema (projeto) ou aviso."""
    achados = list(falhas_leitura)
    vistos_alvo = {}
    for h in todos:
        c, ev, mt = h["camada"], h["evento"], h["matcher"]
        onde = f"{ev}[{mt or '*'}] {nome_curto(h)}"
        if ev not in EVENTOS:
            achados.append((c, f"evento desconhecido: {onde} — nunca dispara (confira o nome na doc de hooks)"))
        if mt not in ("", "*"):
            try:
                re.compile(mt)
            except re.error as e:
                achados.append((c, f"matcher inválido: {onde} — {e}"))
            else:
                if ev in EVENTOS_DE_FERRAMENTA:
                    for parte in mt.split("|"):
                        if re.fullmatch(r"[A-Za-z]+", parte) and parte not in FERRAMENTAS:
                            achados.append((c, f"matcher com ferramenta inexistente: '{parte}' em {onde} — essa parte nunca casa"))
                elif ev == "SessionStart":
                    for parte in mt.split("|"):
                        if re.fullmatch(r"[a-z]+", parte) and parte not in FONTES_DE_SESSAO:
                            achados.append((c, f"matcher de SessionStart desconhecido: '{parte}' em {onde}"))
        if h["tipo"] == "command":
            cmd = h["comando"]
            if c.startswith("projeto") and "/Users/" in cmd:
                achados.append((c, f"caminho fixo de máquina (/Users/) em {onde} — use $CLAUDE_PROJECT_DIR"))
            for m in re.finditer(r"\$\{?CLAUDE_PROJECT_DIR\}?", cmd):
                antes = cmd[:m.start()]
                if antes.count('"') % 2 == 0 and antes.count("'") % 2 == 0:
                    achados.append((c, f"$CLAUDE_PROJECT_DIR sem aspas em {onde} — o caminho tem espaço e parte em dois"))
                    break
            for cru, alvo in caminhos_do_comando(h):
                if alvo in vistos_alvo:
                    estado = vistos_alvo[alvo]
                else:
                    if not os.path.exists(alvo):
                        estado = "ausente"
                    else:
                        _, estado = ler(alvo)
                        if estado == "ok":
                            erro = checar_sintaxe(alvo)
                            estado = ("sintaxe: " + erro) if erro else "ok"
                    vistos_alvo[alvo] = estado
                if estado == "ausente":
                    achados.append((c, f"órfão: {onde} aponta para {rel(alvo)}, que não existe — erra em todo disparo"))
                elif estado == "frio":
                    t = h["timeout"] or TIMEOUT_PADRAO
                    achados.append((c, f"frio na nuvem: {rel(alvo)} não abriu em {FRIO_S}s — {ev}[{mt or '*'}] espera até {t}s "
                                       "em todo disparo (contorno: regravar por rename)"))
                elif estado.startswith("sintaxe"):
                    achados.append((c, f"{estado} em {rel(alvo)} ({onde}) — o hook quebra antes de rodar"))
    # duplicado: mesmo script, mesmo evento, matchers que se cruzam, na mesma camada ou entre camadas
    por_chave = {}
    for h in todos:
        alvos = caminhos_do_comando(h)
        chave_cmd = os.path.basename(alvos[-1][1]) if alvos else h["comando"].strip()
        por_chave.setdefault((h["evento"], chave_cmd), []).append(h)
    for (ev, nome), hs in por_chave.items():
        if len(hs) < 2:
            continue
        for i in range(len(hs)):
            for j in range(i + 1, len(hs)):
                a, b = hs[i], hs[j]
                fa, fb = ferramentas_do_matcher(a["matcher"]), ferramentas_do_matcher(b["matcher"])
                cruza = fa is None or fb is None or bool(fa & fb) or ev not in EVENTOS_DE_FERRAMENTA
                if not cruza:
                    continue
                camada = a["camada"] if a["camada"] == b["camada"] else (
                    a["camada"] if a["camada"].startswith("projeto") and b["camada"].startswith("projeto") else "entre camadas")
                achados.append((camada, f"duplicado: {nome} em {ev} nas camadas {a['camada']} e {b['camada']} "
                                        f"([{a['matcher'] or '*'}] × [{b['matcher'] or '*'}]) — roda duas vezes; "
                                        "confira se uma cópia sobrou"))
    # esquecido: guard sem registro
    citados = {os.path.basename(alvo) for h in todos for _, alvo in caminhos_do_comando(h)}
    scripts = str(CFG.p("scripts"))
    for nome in sorted(os.listdir(scripts)) if os.path.isdir(scripts) else []:
        if nome.startswith("guard-") and nome.endswith(".sh") and nome not in citados:
            achados.append(("projeto", f"esquecido: {CFG.rel('scripts')}/{nome} não está registrado em nenhum hook — o guarda não guarda nada"))
    return achados


def custo(todos):
    linhas = []
    quentes = [(h, classe_de_custo(h)) for h in todos]
    for h, cl in quentes:
        if cl:
            linhas.append(f"{cl}: {h['evento']}[{h['matcher'] or '*'}] {nome_curto(h)} "
                          f"({h['camada']}, até {h['timeout'] or TIMEOUT_PADRAO}s)")
    # Hooks do mesmo evento rodam em paralelo: o pior caso é o maior timeout de cada evento.
    for ferr in ("Write", "Edit"):
        pior = {}
        for h in todos:
            if h["evento"] in ("PreToolUse", "PostToolUse"):
                alvo = ferramentas_do_matcher(h["matcher"])
                if alvo is None or ferr in alvo:
                    t = h["timeout"] or TIMEOUT_PADRAO
                    pior[h["evento"]] = max(pior.get(h["evento"], 0), t)
        if pior:
            n = sum(1 for h in todos if h["evento"] in ("PreToolUse", "PostToolUse")
                    and (ferramentas_do_matcher(h["matcher"]) is None or ferr in ferramentas_do_matcher(h["matcher"])))
            linhas.append(f"{ferr}: {n} hook(s) em cada chamada; espera de pior caso "
                          f"{sum(pior.values())}s (Pre {pior.get('PreToolUse', 0)}s + Post {pior.get('PostToolUse', 0)}s)")
    return linhas


def paridade_codex():
    """`.codex/hooks.json` espelha à mão os hooks de `.claude/settings.json`. Em 2026-10-09 faltava
    o guard-rm no Codex: a regra "nada apagado em definitivo" valia num runtime e não no outro."""
    def chaves(cam):
        texto, estado = ler(cam)
        if estado != "ok":
            return None
        try:
            hooks = (json.loads(texto) or {}).get("hooks") or {}
        except ValueError:
            return None
        return {(ev, b.get("matcher", ""), h.get("command", "")) for ev, blocos in hooks.items()
                for b in blocos for h in b.get("hooks", [])}
    claude = chaves(os.path.join(RAIZ, ".claude", "settings.json"))
    codex = chaves(os.path.join(RAIZ, ".codex", "hooks.json"))
    if claude is None or codex is None:
        return []
    achados = []
    for ev, mt, cmd in sorted(claude - codex):
        achados.append(("projeto", f"paridade: {ev}[{mt or '*'}] {cmd.split('/')[-1].rstrip(chr(34))} está em .claude/settings.json e falta em .codex/hooks.json"))
    for ev, mt, cmd in sorted(codex - claude):
        achados.append(("projeto", f"paridade: {ev}[{mt or '*'}] {cmd.split('/')[-1].rstrip(chr(34))} está em .codex/hooks.json e não em .claude/settings.json"))
    return achados


def main(argv):
    validar = "--validar" in argv
    todos, falhas_leitura, aninhados, sem_instalar = auditar()
    contagem = {}
    for h in todos:
        contagem[h["camada"]] = contagem.get(h["camada"], 0) + 1
    resumo = " · ".join(f"{k} {v}" for k, v in sorted(contagem.items(), key=lambda kv: (not kv[0].startswith("projeto"), kv[0])))
    print(f"  ✓ {len(todos)} hook(s) disparam aqui — {resumo or 'nenhum'}")

    if not validar:
        print("")
        for h in sorted(todos, key=lambda h: (h["camada"], h["evento"], h["matcher"])):
            print(f"    {h['camada']:<22} {h['evento']:<17} [{h['matcher'] or '*'}]  {nome_curto(h)}"
                  f"  ({h['timeout'] or TIMEOUT_PADRAO}s)")
        print("")

    for camada, msg in problemas_de(todos, falhas_leitura) + paridade_codex():
        marca = "!" if camada.startswith("projeto") else "~"
        rotulo = "" if camada.startswith("projeto") else f"[{camada}] "
        print(f"  {marca} {rotulo}{msg}")
    for cam, n in aninhados:
        if n:
            print(f"  - aninhado: {cam} declara {n} hook(s) que NÃO carregam na sessão aberta na raiz "
                  "(só valem se alguém abrir o Claude Code dentro daquela pasta)")
    for nome, _ in sem_instalar:
        print(f"  - plugin {nome} habilitado nas settings mas não instalado nesta máquina: os hooks dele não rodam aqui")
    for linha in custo(todos):
        print(f"  - custo · {linha}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
