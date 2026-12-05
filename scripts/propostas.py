#!/usr/bin/env python3
"""Fila de patches de skill, agente, comando, regra e contexto: propõe, mostra o diff, aplica com decisão.

Uma proposta de patch é a forma executável da proposta do loop de aprendizado
(roles/05-loop-de-aprendizado.md): os quatro campos de sempre (o quê, onde, por que agora,
o que muda, se não fizer) mais as trocas exatas — trecho antigo, que precisa aparecer uma única
vez no alvo, e trecho novo. Quem propõe é o loop ou a sessão; quem aplica é o usuário, com a
decisão escrita.

    python3 <scripts>/propostas.py propor --alvo ia/skills/proprias/x/SKILL.md \
        --titulo ".." --por-que ".." --muda ".." --se-nao ".." --antigo ".." --novo ".."
    python3 <scripts>/propostas.py propor --spec arquivo.json      # ou --spec - (stdin)
    python3 <scripts>/propostas.py listar [--todas]
    python3 <scripts>/propostas.py diff <id>
    python3 <scripts>/propostas.py aprovar <id> --decisao "quem decidiu e por quê"
    python3 <scripts>/propostas.py rejeitar <id> --motivo ".."
    python3 <scripts>/propostas.py reverter <id> --motivo ".."     # desfaz uma aplicada
    python3 <scripts>/propostas.py --validar      # o doctor chama; linha "  !" é problema
    python3 <scripts>/propostas.py --contexto     # uma linha para o hook de sessão (vazio se nada)

O spec JSON aceita: alvo, titulo, por_que, muda, se_nao, origem, evidencia e
trocas: [{"antigo": "..", "novo": ".."}] — ou criar: "conteúdo" para arquivo novo.

Só biblioteca padrão. Sai 0 em --validar mesmo com problema (quem conta é o doctor).
"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import hashlib
import json
import os
import re
import socket
import subprocess
import sys

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))


sys.path.insert(0, AQUI)
import harness_config

CFG = harness_config.carregar()


def achar_raiz() -> str:
    """Raiz do projeto, pela configuração do harness (PROJETO_RAIZ; ver harness_config.py)."""
    return str(CFG.raiz)


RAIZ = achar_raiz()
FILA = os.path.join(str(CFG.p("propostas")), "patches")
APLICADAS = os.path.join(FILA, "aplicadas")
REJEITADAS = os.path.join(FILA, "rejeitadas")

# Onde um patch pode mexer. Gerados, arquivo morto e cofre ficam de fora por construção.
ALVOS_PERMITIDOS = tuple(CFG.rel(k) + "/" for k in ("skills", "fonte_agentes", "fonte_comandos", "fonte_roles")) + \
                   (CFG.rel("ai_dir") + "/contexto/",)
PROIBIDOS = ("/_arquivo/", "/.claude/", "/.agents/", "/.codex/", "/.antigravity/",
             "/_cofre/", "/_gerado", "/__pycache__/")
EXTENSOES = (".md", ".txt", ".yaml", ".yml", ".json", ".py", ".sh", ".tsv", ".csv", ".html", ".css", ".js")
SEGREDO = re.compile(
    r"(sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[0-9A-Z]{16}"
    r"|xox[abprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|Bearer\s+[A-Za-z0-9._-]{20,}"
    r"|(?i:(senha|password|api[_-]?key|token|secret)\s*[:=]\s*['\"]?(?=[A-Za-z_-]*\d)[A-Za-z0-9_-]{16,}))")
CERCA = "~~~~~"
BLOCO = re.compile(r"^~~~~~ (antes|depois|conteudo)\n(.*?)\n~~~~~$", re.S | re.M)
DIAS_VELHA = 30
CORPO_GRANDE = 24_000   # caracteres; acima disso a skill pede references/, não mais corpo


class Erro(Exception):
    pass


def agora() -> dt.datetime:
    return dt.datetime.now().astimezone()


def sha(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def ler(p: str) -> str:
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


def gravar(p: str, texto: str) -> None:
    """Escrita atômica: pasta sincronizada nunca vê arquivo pela metade."""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp-propostas"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(texto)
    os.replace(tmp, p)


def slug(texto: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", texto.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) > 50:
        s = s[:51].rsplit("-", 1)[0]   # corta na palavra, não no meio dela
    return s or "patch"


def uma_linha(texto: str) -> str:
    return " ".join((texto or "").split())


# ---------------------------------------------------------------- alvo

def normalizar_alvo(alvo: str) -> str:
    alvo = alvo.strip()
    if os.path.isabs(alvo):
        alvo = os.path.relpath(os.path.realpath(alvo), os.path.realpath(RAIZ))
    alvo = os.path.normpath(alvo).replace("\\", "/")
    if alvo.startswith("../") or alvo == "..":
        raise Erro("alvo fora do projeto: %s" % alvo)
    if not alvo.startswith(ALVOS_PERMITIDOS):
        raise Erro("alvo fora das áreas permitidas (%s): %s" % (", ".join(ALVOS_PERMITIDOS), alvo))
    if any(x in "/" + alvo for x in PROIBIDOS):
        raise Erro("alvo em área gerada, arquivada ou de segredo: %s" % alvo)
    if not alvo.endswith(EXTENSOES):
        raise Erro("só arquivo de texto (%s): %s" % (" ".join(EXTENSOES), alvo))
    return alvo


def contar(texto: str, trecho: str) -> int:
    return texto.count(trecho) if trecho else 0


def aplicar_trocas(texto: str, trocas: list[dict], inverso: bool = False) -> str:
    """Aplica em memória; cada trecho de origem precisa existir uma única vez no texto da vez."""
    for i, t in enumerate(trocas, 1):
        de, para = (t["novo"], t["antigo"]) if inverso else (t["antigo"], t["novo"])
        n = contar(texto, de)
        if n != 1:
            onde = "o trecho novo" if inverso else "o trecho antigo"
            raise Erro("troca %d: %s aparece %d vez(es) no alvo (precisa ser 1)" % (i, onde, n))
        texto = texto.replace(de, para, 1)
    return texto


def carimbar(texto: str, titulo: str, pid: str, quando: dt.datetime) -> tuple[str, list[str]]:
    """Atualiza validado_em e insere a linha do ## Histórico quando o alvo usa esse padrão."""
    notas = []
    data = quando.strftime("%Y-%m-%d")
    if texto.startswith("---\n"):
        fim = texto.find("\n---", 4)
        if fim > 0 and re.search(r"^validado_em:", texto[:fim], re.M):
            fm = re.sub(r"^validado_em:.*$", "validado_em: " + data, texto[:fim], count=1, flags=re.M)
            texto = fm + texto[fim:]
            notas.append("validado_em → " + data)
    m = re.search(r"^## Histórico\s*\n+(\|[^\n]*\|)\n(\|[-:| ]+\|)\n", texto, re.M)
    if m:
        colunas = [c.strip().lower() for c in m.group(1).strip("|").split("|")]
        if len(colunas) == 3:
            linha = "| %s | %s (patch `%s`, aprovado pelo usuário). | fundador |\n" % (data, uma_linha(titulo).replace("|", "/"), pid)
            texto = texto[:m.end()] + linha + texto[m.end():]
            notas.append("linha nova no ## Histórico")
        else:
            notas.append("## Histórico com %d colunas: linha não inserida, registre à mão" % len(colunas))
    return texto, notas


# ---------------------------------------------------------------- arquivo da proposta

def renderizar(p: dict) -> str:
    fm = ["---", "tipo: patch"]
    for k in ("id", "alvo", "origem", "criado_em", "base_sha256", "status"):
        fm.append("%s: %s" % (k, p.get(k, "")))
    fm.append("---")
    corpo = [
        "# " + uma_linha(p["titulo"]),
        "",
        "**Onde:** `%s`" % p["alvo"],
        "**Por que agora:** " + uma_linha(p["por_que"]),
        "**O que muda na prática:** " + uma_linha(p["muda"]),
        "**Se não fizer:** " + uma_linha(p["se_nao"]),
    ]
    if p.get("evidencia"):
        corpo.append("**Evidência:** " + uma_linha(p["evidencia"]))
    corpo += ["", "> Proposta de patch — nada foi aplicado. Revise com `python3 <scripts>/propostas.py diff %s`;" % p["id"],
              "> aplique com `aprovar %s --decisao \"..\"` ou descarte com `rejeitar`." % p["id"], ""]
    if p.get("criar") is not None:
        corpo += ["## Arquivo novo", "", CERCA + " conteudo", p["criar"], CERCA, ""]
    for i, t in enumerate(p.get("trocas") or [], 1):
        corpo += ["## Troca %d" % i, "", CERCA + " antes", t["antigo"], CERCA, "", CERCA + " depois", t["novo"], CERCA, ""]
    if p.get("decisoes"):
        corpo += ["## Decisão", ""] + ["- " + d for d in p["decisoes"]] + [""]
    return "\n".join(fm + corpo)


def interpretar(caminho_arq: str) -> dict:
    texto = ler(caminho_arq)
    if not texto.startswith("---\n"):
        raise Erro("sem frontmatter")
    fim = texto.find("\n---\n", 4)
    if fim < 0:
        raise Erro("frontmatter sem fechamento")
    p: dict = {}
    for linha in texto[4:fim].splitlines():
        if ":" in linha:
            k, v = linha.split(":", 1)
            p[k.strip()] = v.strip()
    if p.get("tipo") != "patch":
        raise Erro("tipo diferente de patch")
    corpo = texto[fim + 5:]
    titulo = re.search(r"^# (.+)$", corpo, re.M)
    p["titulo"] = titulo.group(1).strip() if titulo else p.get("id", "")
    for campo, rotulo in (("por_que", "Por que agora"), ("muda", "O que muda na prática"),
                          ("se_nao", "Se não fizer"), ("evidencia", "Evidência")):
        m = re.search(r"^\*\*%s:\*\* (.*)$" % re.escape(rotulo), corpo, re.M)
        p[campo] = m.group(1).strip() if m else ""
    blocos = BLOCO.findall(corpo)
    trocas, criar = [], None
    pendente = None
    for tipo, conteudo in blocos:
        if tipo == "conteudo":
            criar = conteudo
        elif tipo == "antes":
            pendente = conteudo
        elif tipo == "depois":
            if pendente is None:
                raise Erro("bloco 'depois' sem 'antes'")
            trocas.append({"antigo": pendente, "novo": conteudo})
            pendente = None
    if pendente is not None:
        raise Erro("bloco 'antes' sem 'depois'")
    if not trocas and criar is None:
        raise Erro("nenhuma troca nem arquivo novo")
    p["trocas"], p["criar"] = trocas, criar
    dec = re.search(r"^## Decisão\n\n((?:- .*\n?)+)", corpo, re.M)
    p["decisoes"] = [l[2:] for l in dec.group(1).splitlines()] if dec else []
    p["_arquivo"] = caminho_arq
    return p


def listar_arquivos(pasta: str) -> list[str]:
    if not os.path.isdir(pasta):
        return []
    return sorted(os.path.join(pasta, n) for n in os.listdir(pasta)
                  if n.endswith(".md") and not n.startswith((".", "_")) and n != "README.md")


def achar(pid: str, pastas=(FILA, APLICADAS, REJEITADAS)) -> dict:
    achados = []
    for pasta in pastas:
        for arq in listar_arquivos(pasta):
            nome = os.path.basename(arq)[:-3]
            if nome == pid or nome.startswith(pid):
                achados.append(arq)
    if not achados:
        raise Erro("proposta não encontrada: %s" % pid)
    exatos = [a for a in achados if os.path.basename(a)[:-3] == pid]
    if len(exatos) == 1:
        achados = exatos
    if len(achados) > 1:
        raise Erro("id ambíguo (%s): %s" % (pid, ", ".join(os.path.basename(a) for a in achados)))
    return interpretar(achados[0])


# ---------------------------------------------------------------- situação

def situacao(p: dict) -> tuple[str, str, str | None]:
    """(estado, explicação, texto novo) — estado: aplicavel | conflito."""
    alvo = os.path.join(RAIZ, p["alvo"])
    try:
        normalizar_alvo(p["alvo"])
    except Erro as e:
        return "conflito", str(e), None
    if p.get("criar") is not None:
        if os.path.exists(alvo):
            return "conflito", "o arquivo a criar já existe", None
        return "aplicavel", "arquivo novo", p["criar"]
    if not os.path.isfile(alvo):
        return "conflito", "alvo não existe mais", None
    atual = ler(alvo)
    try:
        novo = aplicar_trocas(atual, p["trocas"])
    except Erro as e:
        return "conflito", str(e), None
    mudou = p.get("base_sha256") and sha(atual) != p["base_sha256"]
    return "aplicavel", ("alvo mudou desde a proposta, mas as trocas ainda casam" if mudou else "alvo intacto"), novo


def idade_dias(p: dict) -> int:
    try:
        criado = dt.datetime.fromisoformat(p.get("criado_em", ""))
        return (agora() - criado).days
    except ValueError:
        return 0


# ---------------------------------------------------------------- comandos

def cmd_propor(a) -> int:
    if a.spec:
        spec = json.load(sys.stdin if a.spec == "-" else open(a.spec, encoding="utf-8"))
    else:
        spec = {"alvo": a.alvo, "titulo": a.titulo, "por_que": a.por_que, "muda": a.muda,
                "se_nao": a.se_nao, "evidencia": a.evidencia, "origem": a.origem}
        if a.criar is not None:
            spec["criar"] = a.criar
        elif a.antigo is not None or a.novo is not None:
            spec["trocas"] = [{"antigo": a.antigo or "", "novo": a.novo or ""}]
    for campo in ("alvo", "titulo", "por_que", "muda", "se_nao"):
        if not uma_linha(spec.get(campo) or ""):
            raise Erro("falta o campo %s — sem os quatro campos não é proposta, é opinião (roles/05)" % campo)
    alvo = normalizar_alvo(spec["alvo"])
    trocas = spec.get("trocas") or []
    criar = spec.get("criar")
    if bool(trocas) == (criar is not None):
        raise Erro("informe trocas (antigo/novo) ou criar — um dos dois")
    pedacos = [criar] if criar is not None else [x for t in trocas for x in (t.get("antigo", ""), t.get("novo", ""))]
    for pedaco in pedacos:
        if not isinstance(pedaco, str):
            raise Erro("trechos precisam ser texto")
        if re.search(r"^~~~~~", pedaco, re.M):
            raise Erro("trecho contém uma linha começando com ~~~~~ (a cerca do formato)")
    for t in trocas:
        if not t.get("antigo"):
            raise Erro("troca com trecho antigo vazio: para acrescentar, use como âncora a linha anterior")
        if t["antigo"] == t.get("novo"):
            raise Erro("troca sem efeito: antigo e novo iguais")
    texto_novo = "\n".join(p for p in pedacos[1::2] if p) if criar is None else criar
    if SEGREDO.search(texto_novo or ""):
        raise Erro("o trecho novo parece conter segredo — segredo só no cofre (AGENTS.md)")
    caminho_alvo = os.path.join(RAIZ, alvo)
    base = ""
    if criar is None:
        if not os.path.isfile(caminho_alvo):
            raise Erro("alvo não existe: %s" % alvo)
        atual = ler(caminho_alvo)
        aplicar_trocas(atual, trocas)   # falha cedo se o antigo não casa uma vez
        base = sha(atual)
        resultado = aplicar_trocas(atual, trocas)
    else:
        if os.path.exists(caminho_alvo):
            raise Erro("o arquivo a criar já existe: %s" % alvo)
        resultado = criar
    # duplicata: mesma troca já pendente no mesmo alvo
    for arq in listar_arquivos(FILA):
        try:
            outra = interpretar(arq)
        except Erro:
            continue
        if outra["alvo"] == alvo and outra["trocas"] == trocas and outra["criar"] == criar:
            raise Erro("proposta idêntica já pendente: %s" % outra["id"])
    quando = agora()
    pid = "%s-%s" % (quando.strftime("%Y-%m-%d"), slug(spec["titulo"]))
    base_id, n = pid, 2
    while any(os.path.exists(os.path.join(d, pid + ".md")) for d in (FILA, APLICADAS, REJEITADAS)):
        pid, n = "%s-%d" % (base_id, n), n + 1
    p = {"id": pid, "alvo": alvo, "origem": uma_linha(spec.get("origem") or "sessao"),
         "criado_em": quando.isoformat(timespec="seconds"), "base_sha256": base, "status": "pendente",
         "titulo": spec["titulo"], "por_que": spec["por_que"], "muda": spec["muda"],
         "se_nao": spec["se_nao"], "evidencia": spec.get("evidencia") or "",
         "trocas": trocas, "criar": criar}
    gravar(os.path.join(FILA, pid + ".md"), renderizar(p))
    print("✓ proposta %s na fila (%s)" % (pid, alvo))
    if alvo.endswith(".md") and len(resultado) > CORPO_GRANDE:
        print("  ~ o alvo ficaria com %d caracteres: considere mover detalhe para references/" % len(resultado))
    return 0


def cmd_listar(a) -> int:
    pastas = [(FILA, "pendente")] + ([(APLICADAS, "aplicada"), (REJEITADAS, "rejeitada")] if a.todas else [])
    linhas = []
    for pasta, rotulo in pastas:
        for arq in listar_arquivos(pasta):
            try:
                p = interpretar(arq)
            except Erro as e:
                linhas.append(("!", os.path.basename(arq)[:-3], "?", "ilegível: %s" % e))
                continue
            if rotulo == "pendente":
                estado, porque, _ = situacao(p)
                marca = "✓" if estado == "aplicavel" else "!"
                info = "%s · %d dia(s) · %s" % (porque, idade_dias(p), p["titulo"])
            else:
                marca = "·"
                info = "%s · %s" % (p.get("status", rotulo), p["titulo"])
            linhas.append((marca, p["id"], p["alvo"], info))
    if a.json:
        print(json.dumps([dict(zip(("marca", "id", "alvo", "info"), l)) for l in linhas], ensure_ascii=False, indent=2))
        return 0
    if not linhas:
        print("Nenhuma proposta de patch pendente.")
        return 0
    for marca, pid, alvo, info in linhas:
        print("%s %s\n    %s\n    %s" % (marca, pid, alvo, info))
    pend = sum(1 for l in linhas if l[0] in "✓!" and os.path.exists(os.path.join(FILA, l[1] + ".md")))
    if pend:
        print("\n%d pendente(s). Ver: propostas.py diff <id> · aplicar: aprovar <id> --decisao \"..\"" % pend)
    return 0


def cmd_diff(a) -> int:
    p = achar(a.id)
    alvo = os.path.join(RAIZ, p["alvo"])
    print("# %s\n# %s · status %s · origem %s" % (p["titulo"], p["alvo"], p.get("status"), p.get("origem")))
    print("# por que: %s" % p.get("por_que", ""))
    if p.get("status") == "pendente":
        estado, porque, novo = situacao(p)
        if estado != "aplicavel":
            print("! não aplicável: %s" % porque)
            for i, t in enumerate(p["trocas"], 1):
                print("\n--- troca %d (antes)\n%s\n+++ troca %d (depois)\n%s" % (i, t["antigo"], i, t["novo"]))
            return 1
        antes = ler(alvo) if os.path.isfile(alvo) else ""
    else:
        # já decidida: mostra a troca registrada, não o arquivo de hoje
        antes = "\n".join(t["antigo"] for t in p["trocas"]) if p["trocas"] else ""
        novo = "\n".join(t["novo"] for t in p["trocas"]) if p["trocas"] else (p.get("criar") or "")
    diff = difflib.unified_diff(antes.splitlines(keepends=True), novo.splitlines(keepends=True),
                                fromfile="a/" + p["alvo"], tofile="b/" + p["alvo"], n=3)
    saida = "".join(diff)
    sys.stdout.write(saida if saida.endswith("\n") or not saida else saida + "\n")
    return 0


def mover(p: dict, destino: str, status: str, nota: str) -> str:
    p["status"] = status
    p.setdefault("decisoes", []).append("%s · %s · %s · %s" % (
        agora().strftime("%Y-%m-%d %H:%M"), status, uma_linha(nota), socket.gethostname().split(".")[0]))
    novo_caminho = os.path.join(destino, os.path.basename(p["_arquivo"]))
    gravar(p["_arquivo"], renderizar(p))          # registra a decisão no próprio arquivo…
    if os.path.abspath(novo_caminho) != os.path.abspath(p["_arquivo"]):
        os.makedirs(destino, exist_ok=True)
        os.replace(p["_arquivo"], novo_caminho)   # …e move: nada é apagado
    return novo_caminho


def proximos_passos(alvo: str) -> None:
    s = CFG.rel("scripts")
    print("  → rode: bash %s/install.sh && python3 %s/catalogo.py --gerar && bash %s/doctor.sh" % (s, s, s))


def cmd_aprovar(a) -> int:
    if len(uma_linha(a.decisao)) < 10:
        raise Erro("--decisao precisa dizer quem decidiu e por quê (mínimo 10 caracteres)")
    ids = [os.path.basename(x)[:-3] for x in listar_arquivos(FILA)] if a.id == "todas" else [a.id]
    if not ids:
        print("Nenhuma proposta pendente.")
        return 0
    falhas = 0
    for pid in ids:
        p = achar(pid, pastas=(FILA,))
        estado, porque, novo = situacao(p)
        if estado != "aplicavel":
            print("! %s não aplicado: %s — reproponha sobre o arquivo atual" % (p["id"], porque))
            falhas += 1
            continue
        alvo = os.path.join(RAIZ, p["alvo"])
        novo, notas = carimbar(novo, p["titulo"], p["id"], agora())
        gravar(alvo, novo)
        mover(p, APLICADAS, "aplicada", a.decisao)
        print("✓ %s aplicado em %s%s" % (p["id"], p["alvo"], (" (" + "; ".join(notas) + ")") if notas else ""))
        proximos_passos(p["alvo"])
    return 1 if falhas else 0


def cmd_rejeitar(a) -> int:
    if len(uma_linha(a.motivo)) < 5:
        raise Erro("--motivo é obrigatório: é ele que afina a próxima triagem")
    p = achar(a.id, pastas=(FILA,))
    mover(p, REJEITADAS, "rejeitada", a.motivo)
    print("✓ %s rejeitada" % p["id"])
    return 0


def cmd_reverter(a) -> int:
    if len(uma_linha(a.motivo)) < 5:
        raise Erro("--motivo é obrigatório")
    p = achar(a.id, pastas=(APLICADAS,))
    if p.get("status") != "aplicada":
        raise Erro("só proposta com status aplicada se reverte (está: %s)" % p.get("status"))
    alvo = os.path.join(RAIZ, p["alvo"])
    if p.get("criar") is not None:
        lixeira = os.path.expanduser("~/.Trash")
        if not os.path.isfile(alvo):
            raise Erro("o arquivo criado não existe mais")
        os.makedirs(lixeira, exist_ok=True)
        destino = os.path.join(lixeira, "%s-%s" % (agora().strftime("%Y%m%d%H%M%S"), os.path.basename(alvo)))
        os.replace(alvo, destino)
        print("✓ arquivo criado foi para a Lixeira: %s" % destino)
    else:
        if not os.path.isfile(alvo):
            raise Erro("alvo não existe mais")
        texto = aplicar_trocas(ler(alvo), p["trocas"], inverso=True)
        gravar(alvo, texto)
        print("✓ trocas de %s desfeitas em %s (o ## Histórico e o validado_em ficam: registre a reversão se o alvo usar)" % (p["id"], p["alvo"]))
    mover(p, APLICADAS, "revertida", a.motivo)
    proximos_passos(p["alvo"])
    return 0


def cmd_validar() -> int:
    """Formato do doctor: '  !' conta como problema, '  ~' é aviso, '  ✓' é ok."""
    pend = listar_arquivos(FILA)
    probs = 0
    for arq in pend:
        nome = os.path.basename(arq)
        try:
            p = interpretar(arq)
        except Erro as e:
            print("  ! %s ilegível: %s" % (nome, e))
            probs += 1
            continue
        estado, porque, _ = situacao(p)
        if estado != "aplicavel":
            print("  ! %s em conflito: %s" % (p["id"], porque))
            probs += 1
        elif idade_dias(p) > DIAS_VELHA:
            print("  ~ %s pendente há %d dias: aprovar ou rejeitar" % (p["id"], idade_dias(p)))
    for pasta in (APLICADAS, REJEITADAS):
        for arq in listar_arquivos(pasta):
            try:
                interpretar(arq)
            except Erro as e:
                print("  ! %s ilegível: %s" % (os.path.relpath(arq, FILA), e))
                probs += 1
    if not probs:
        print("  ✓ %d patch(es) pendente(s), todos aplicáveis" % len(pend))
    return 0


def cmd_contexto() -> int:
    pend = listar_arquivos(FILA)
    if pend:
        print("📋 %d patch(es) de skill/regra aguardando decisão — `python3 <scripts>/propostas.py listar` "
              "ou /revisar-propostas." % len(pend))
    return 0


def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if argv[:1] == ["--validar"]:
        return cmd_validar()
    if argv[:1] == ["--contexto"]:
        return cmd_contexto()
    ap = argparse.ArgumentParser(prog="propostas.py", description="Fila de patches com aprovação humana.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("propor", help="põe um patch na fila (não aplica)")
    pr.add_argument("--spec", help="JSON com os campos e as trocas; '-' lê do stdin")
    pr.add_argument("--alvo")
    pr.add_argument("--titulo")
    pr.add_argument("--por-que", dest="por_que")
    pr.add_argument("--muda")
    pr.add_argument("--se-nao", dest="se_nao")
    pr.add_argument("--evidencia", default="")
    pr.add_argument("--origem", default="sessao", help="sessao | negocio-loop | <id do loop> | manual")
    pr.add_argument("--antigo")
    pr.add_argument("--novo")
    pr.add_argument("--criar", help="conteúdo de arquivo novo (no lugar de antigo/novo)")
    li = sub.add_parser("listar", help="pendentes (ou --todas)")
    li.add_argument("--todas", action="store_true")
    li.add_argument("--json", action="store_true")
    di = sub.add_parser("diff", help="mostra o diff unificado")
    di.add_argument("id")
    ap_ = sub.add_parser("aprovar", help="aplica; exige --decisao")
    ap_.add_argument("id", help="id (ou prefixo único), ou 'todas'")
    ap_.add_argument("--decisao", required=True)
    rj = sub.add_parser("rejeitar")
    rj.add_argument("id")
    rj.add_argument("--motivo", required=True)
    rv = sub.add_parser("reverter", help="desfaz uma proposta aplicada")
    rv.add_argument("id")
    rv.add_argument("--motivo", required=True)
    a = ap.parse_args(argv)
    try:
        return {"propor": cmd_propor, "listar": cmd_listar, "diff": cmd_diff, "aprovar": cmd_aprovar,
                "rejeitar": cmd_rejeitar, "reverter": cmd_reverter}[a.cmd](a)
    except Erro as e:
        print("✗ " + str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
