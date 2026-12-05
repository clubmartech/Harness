#!/usr/bin/env python3
r"""Registro, portão e diário dos loops da camada de IA.

Um loop aqui é qualquer coisa que roda de novo sem alguém digitar o pedido: um comando
em /loop, um agendamento do launchd, um hook, um agente de lote. A regra que eles
seguem está em roles/07-engenharia-de-loop.md; este script é a parte dela que não
depende de lembrar.

    python3 <scripts>/loops.py --validar              # o doctor chama; linha "  !" é problema
    python3 <scripts>/loops.py --status               # tabela legível: nível, última rodada, pendências
    python3 <scripts>/loops.py --contexto             # resumo curto para o hook de sessão
    python3 <scripts>/loops.py --checar <id>          # portão de entrada: sai 0 (pode rodar) ou 2 (pare)
    python3 <scripts>/loops.py --registrar <id> --resultado ok|vazio|falha|escalou \
        --resumo "..." [--plano ".."] [--criterio ".."] [--evidencia ".."] \
        [--veredito aprovado|reprovado|escalado|sem-verificacao] [--erro ".."] \
        [--acoes N] [--escalacoes N]
    python3 <scripts>/loops.py --rearmar <id> "decisão"   # fecha circuito aberto; exige a decisão escrita
    python3 <scripts>/loops.py --pausar [motivo]      # chave geral: todo --checar passa a sair 2
    python3 <scripts>/loops.py --retomar

Por que existe: sem estado, o loop tem amnésia a cada rodada; sem diário, ninguém
responde "por que ele fez aquilo na terça?"; sem portão, o loop que falha tenta de novo
para sempre. As três falhas estão em roles/07-engenharia-de-loop.md, seção "Modos de falha".

Só biblioteca padrão. Sai 0 em --validar mesmo com problema (quem conta é o doctor).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))


sys.path.insert(0, AQUI)
import harness_config

CFG = harness_config.carregar()


def achar_raiz() -> str:
    """Raiz do projeto, pela configuração do harness (PROJETO_RAIZ, ver harness_config.py)."""
    return str(CFG.raiz)


RAIZ = achar_raiz()
REGISTRO = str(CFG.p("registro_loops"))
PAUSA = os.path.join(str(CFG.p("fonte_loops")), "PAUSAR")

AGE = ("relata", "propoe", "prepara", "altera")   # do menos ao mais arriscado
GATILHOS = ("relogio", "evento", "pedido")         # cron/launchd/loop · hook · alguém pede
RESULTADOS = ("ok", "vazio", "falha", "escalou")
VEREDITOS = ("aprovado", "reprovado", "escalado", "sem-verificacao")
OBRIGATORIOS = ("id", "objetivo", "nao_faz", "age", "estagio", "gatilho", "executor",
                "verificador", "estado", "log", "orcamento", "parada", "escala_para",
                "registrado_em")
LOG_MAX = 500   # linhas mantidas no diário de cada loop


def agora() -> dt.datetime:
    return dt.datetime.now().astimezone()


def ler_registro() -> dict:
    with open(REGISTRO, encoding="utf-8") as f:
        return json.load(f)


def caminho(rel: str) -> str:
    return os.path.join(RAIZ, rel)


def ler_log(rel: str) -> list[dict]:
    p = caminho(rel)
    if not os.path.isfile(p):
        return []
    out = []
    with open(p, encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip()
            if not linha:
                continue
            try:
                out.append(json.loads(linha))
            except json.JSONDecodeError:
                continue
    return out


def ts(s: str) -> dt.datetime | None:
    try:
        d = dt.datetime.fromisoformat(s)
        return d if d.tzinfo else d.astimezone()
    except Exception:
        return None


def pendencias(estado_rel: str) -> list[str]:
    """Itens '- [ ]' sob '## Aguardando humano' no ESTADO.md."""
    p = caminho(estado_rel)
    if not os.path.isfile(p):
        return []
    itens, dentro = [], False
    with open(p, encoding="utf-8") as f:
        for linha in f:
            if linha.startswith("## "):
                dentro = linha.strip().lower().startswith("## aguardando humano")
                continue
            if dentro and linha.lstrip().startswith("- [ ]"):
                itens.append(linha.strip()[6:].strip())
    return itens


def circuito(reg: dict, loop: dict, log: list[dict]) -> str | None:
    """Disjuntor: N falhas seguidas, ou o mesmo erro repetido. Devolve o motivo ou None.

    Aberto, fica aberto: rodada boa registrada depois NÃO fecha o circuito — só uma linha
    de rearme (loops.py --rearmar, com a decisão humana escrita). Sem isso, qualquer
    --registrar ok contornaria o disjuntor sem ninguém decidir nada.
    """
    lim = reg.get("circuito", {})
    n_falhas = int(lim.get("falhas_seguidas", 3))
    n_mesmo = int(lim.get("mesmo_erro", 2))
    aberto, seguidas, mesmo, ultimo_erro = None, 0, 0, None
    for e in log:
        if e.get("rearme"):
            aberto, seguidas, mesmo, ultimo_erro = None, 0, 0, None
            continue
        if aberto:
            continue
        if e.get("resultado") == "falha":
            seguidas += 1
            erro = (e.get("erro") or "").strip()
            mesmo = mesmo + 1 if erro and erro == ultimo_erro else 1
            ultimo_erro = erro
            if seguidas >= n_falhas:
                aberto = f"{seguidas} falhas seguidas (limite {n_falhas})"
            elif erro and mesmo >= n_mesmo:
                aberto = f"o mesmo erro {mesmo}× seguidas: {erro[:80]}"
        else:
            seguidas, mesmo, ultimo_erro = 0, 0, None
    return aberto


def ultima(log: list[dict]) -> dict | None:
    return log[-1] if log else None


def atraso(loop: dict, log: list[dict]) -> str | None:
    """Rodada recente pesa mais que arquivo em disco: loop registrado que não roda é achado."""
    cad = loop.get("cadencia_horas")
    if not cad:
        return None
    limite = dt.timedelta(hours=float(cad) * 2)
    u = ultima(log)
    ref = ts(u["ts"]) if u else ts(loop.get("registrado_em", "") + "T00:00:00")
    if ref is None:
        return None
    passou = agora() - ref
    if passou <= limite:
        return None
    dias = passou.days
    if u:
        return f"última rodada há {dias} dia(s); cadência esperada {cad}h"
    return f"nenhuma rodada registrada em {dias} dia(s) desde o registro; cadência esperada {cad}h"


# ---------------------------------------------------------------- validar

_alertas_loop = 0


def alerta(msg: str) -> None:
    """Toda linha de problema passa por aqui: o ✓ do loop só sai se nenhuma saiu."""
    global _alertas_loop
    _alertas_loop += 1
    print(f"  ! {msg}")


def validar() -> int:
    if not os.path.isfile(REGISTRO):
        print("  - REGISTRO.json (registro_loops) ausente: nenhum loop declarado")
        return 0
    try:
        reg = ler_registro()
    except Exception as e:
        print(f"  ! REGISTRO.json (registro_loops) ilegível: {e}")
        return 0

    if os.path.exists(PAUSA):
        motivo = open(PAUSA, encoding="utf-8").read().strip() or "sem motivo escrito"
        print(f"  ! pausa geral ATIVA (loops/PAUSAR): {motivo} — retome com loops.py --retomar")

    ids = set()
    for loop in reg.get("loops", []):
        try:
            validar_loop(reg, loop, ids)
        except Exception as e:   # registro malformado não pode derrubar o validador em silêncio
            alerta(f"loop {loop.get('id', '?')}: registro malformado ({type(e).__name__}: {e})")

    # Pasta de loop que ninguém registrou é estado órfão.
    base = str(CFG.p("fonte_loops"))
    for nome in sorted(os.listdir(base)):
        if os.path.isdir(os.path.join(base, nome)) and not nome.startswith(("_", ".")) and nome not in ids:
            print(f"  ! loops/{nome}/ existe mas não está no REGISTRO.json")
    return 0


def validar_loop(reg: dict, loop: dict, ids: set) -> None:
    global _alertas_loop
    _alertas_loop = 0
    lid = loop.get("id", "?")
    if lid in ids:
        alerta(f"loop {lid}: id duplicado no registro")
    ids.add(lid)
    falta = [k for k in OBRIGATORIOS if loop.get(k) in (None, "", [])]
    if falta:
        alerta(f"loop {lid}: campo(s) obrigatório(s) vazio(s): {', '.join(falta)}")
        return
    if not isinstance(loop["estagio"], int) or isinstance(loop["estagio"], bool):
        alerta(f"loop {lid}: estagio={loop['estagio']!r} precisa ser inteiro 1 a 4, sem aspas")
        return
    for k in ("toca_externo", "reversivel"):
        if k in loop and not isinstance(loop[k], bool):
            alerta(f"loop {lid}: {k}={loop[k]!r} precisa ser true ou false")
    if loop.get("gatilho_tipo") not in GATILHOS:
        alerta(f"loop {lid}: gatilho_tipo={loop.get('gatilho_tipo')!r} — use um de {GATILHOS}")
    if loop["age"] not in AGE:
        alerta(f"loop {lid}: age={loop['age']!r} — use um de {AGE}")
    if loop["estagio"] not in (1, 2, 3, 4):
        alerta(f"loop {lid}: estagio={loop['estagio']!r} — 1 a 4 (roles/03-execucao-e-automacao.md)")

    # Teto por tipo de ação, quando o projeto declara um mais rígido (projeto só de documentos: só
    # quem relata chega ao 4). Vem do REGISTRO, não do código: a regra é do projeto.
    teto = reg.get("teto_por_age", {}).get(loop["age"])
    if teto and loop["estagio"] > int(teto):
        alerta(f"loop {lid}: {loop['age']} no estágio {loop['estagio']}, acima do teto {teto} declarado em teto_por_age — roles/07")
    # roles/03: o que publica, envia, gasta ou mexe em produção nunca chega ao estágio 4.
    if loop.get("toca_externo") and loop["estagio"] >= 4:
        alerta(f"loop {lid}: toca_externo=true no estágio 4 — a regra de estágios proíbe (roles/03 ou 07); volte ao 3")
    # Alterar sozinho exige reversível declarado.
    if loop["estagio"] == 4 and loop["age"] == "altera" and not loop.get("reversivel"):
        alerta(f"loop {lid}: altera no estágio 4 sem reversivel=true — roles/07")
    # roles/03: agendado por relógio é só leitura e preparo. Alterar exige a regra do
    # próprio loop autorizando por escrito (ex.: roles/05 para o negocio-loop).
    if loop.get("gatilho_tipo") == "relogio" and loop["age"] == "altera":
        aut = loop.get("autorizado_por", "")
        if not aut or not os.path.isfile(caminho(aut)):
            alerta(f"loop {lid}: altera por relógio sem 'autorizado_por' apontando a regra que permite — agendado só lê e prepara (roles/03 ou 07)")
        elif lid not in open(caminho(aut), encoding="utf-8", errors="ignore").read():
            alerta(f"loop {lid}: '{aut}' não menciona o loop — autorização tem de ser explícita")
    # Maker/checker: quem faz não aprova o próprio trabalho.
    if loop["age"] in ("prepara", "altera") and loop["estagio"] >= 2:
        v = str(loop["verificador"]).strip().lower()
        if v in ("", "nenhum", str(loop["executor"]).strip().lower()):
            alerta(f"loop {lid}: verificador ausente ou igual ao executor — maker/checker (roles/07)")

    for k in ("executor", "estado"):
        alvo = loop[k]
        if alvo.startswith((CFG.rel("ai_dir") + "/", ".claude/")) and not os.path.exists(caminho(alvo)):
            alerta(f"loop {lid}: {k} aponta para caminho inexistente: {alvo}")
    if not os.path.isdir(os.path.dirname(caminho(loop["log"]))):
        alerta(f"loop {lid}: pasta do log não existe: {os.path.dirname(loop['log'])}")

    log = ler_log(loop["log"])
    c = circuito(reg, loop, log)
    if c:
        alerta(f"loop {lid}: circuito ABERTO — {c}. Não rode de novo; leia o diário e decida")
    a = atraso(loop, log)
    if a:
        alerta(f"loop {lid}: atrasado — {a}")
    pend = pendencias(loop["estado"])
    if pend:
        print(f"  · loop {lid}: {len(pend)} item(ns) aguardando humano em {loop['estado']}")
    if _alertas_loop == 0:
        u = ultima(log)
        quando = u["ts"][:16].replace("T", " ") if u else "nunca"
        print(f"  ✓ loop {lid} (estágio {loop['estagio']}, {loop['age']}) — última rodada: {quando}")


# ---------------------------------------------------------------- status / contexto

def status() -> int:
    reg = ler_registro()
    if os.path.exists(PAUSA):
        print("PAUSA GERAL ATIVA —", open(PAUSA, encoding="utf-8").read().strip())
    print(f"{'loop':<24} {'est.':<5} {'age':<8} {'última rodada':<17} {'res.':<8} {'pend.':<6} alerta")
    for loop in reg.get("loops", []):
        log = ler_log(loop["log"])
        u = ultima(log)
        quando = u["ts"][:16].replace("T", " ") if u else "nunca"
        res = u.get("resultado", "") if u else ""
        alerta = circuito(reg, loop, log) or atraso(loop, log) or ""
        print(f"{loop['id']:<24} {loop['estagio']:<5} {loop['age']:<8} {quando:<17} {res:<8} "
              f"{len(pendencias(loop['estado'])):<6} {alerta}")
    return 0


def contexto() -> int:
    """Uma linha por fato que pede atenção. Silêncio quando está tudo em dia."""
    if not os.path.isfile(REGISTRO):
        return 0
    try:
        reg = ler_registro()
    except Exception:
        print("- REGISTRO.json (registro_loops) ilegível (rode loops.py --validar).")
        return 0
    linhas = []
    if os.path.exists(PAUSA):
        linhas.append("- Pausa geral dos loops ATIVA (loops/PAUSAR).")
    for loop in reg.get("loops", []):
        log = ler_log(loop.get("log", ""))
        c = circuito(reg, loop, log)
        if c:
            linhas.append(f"- Loop {loop['id']}: circuito aberto ({c}).")
        a = atraso(loop, log)
        if a:
            linhas.append(f"- Loop {loop['id']}: {a}.")
        pend = pendencias(loop.get("estado", ""))
        if pend:
            linhas.append(f"- Loop {loop['id']}: {len(pend)} item(ns) aguardando humano em {loop['estado']}.")
    if linhas:
        print("\n".join(linhas))
    return 0


# ---------------------------------------------------------------- checar / registrar

def achar(reg: dict, lid: str) -> dict:
    for loop in reg.get("loops", []):
        if loop.get("id") == lid:
            return loop
    print(f"loop desconhecido: {lid} — registre em REGISTRO.json (registro_loops) antes de rodar", file=sys.stderr)
    sys.exit(2)


def checar(lid: str) -> int:
    """Portão de entrada. Exit 0 = pode rodar. Exit 2 = pare e não tente contornar."""
    reg = ler_registro()
    loop = achar(reg, lid)
    if os.path.exists(PAUSA):
        print(f"PARE: pausa geral ativa — {open(PAUSA, encoding='utf-8').read().strip()}")
        return 2
    if loop.get("pausado"):
        print(f"PARE: o loop {lid} está pausado no registro ({loop.get('pausado')})")
        return 2
    c = circuito(reg, loop, ler_log(loop["log"]))
    if c:
        print(f"PARE: circuito aberto — {c}. Escreva o resumo em {loop['estado']} "
              f"(Aguardando humano) e saia. Não aumente o limite para continuar.")
        return 2
    pend = pendencias(loop["estado"])
    print(f"ok: {lid} pode rodar (estágio {loop['estagio']}, {loop['age']}); "
          f"{len(pend)} item(ns) aguardando humano — leia {loop['estado']} antes de agir")
    return 0


def arg(nome: str, padrao: str = "") -> str:
    if nome in sys.argv:
        i = sys.argv.index(nome)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return padrao


def registrar(lid: str, rearme: bool = False) -> int:
    reg = ler_registro()
    loop = achar(reg, lid)
    resultado = arg("--resultado")
    if resultado not in RESULTADOS:
        print(f"--resultado deve ser um de {RESULTADOS}", file=sys.stderr)
        return 1
    resumo = arg("--resumo")
    if not resumo:
        print("--resumo é obrigatório: uma linha com o que a rodada fez (ou 'nada novo')", file=sys.stderr)
        return 1
    veredito = arg("--veredito", "sem-verificacao")
    if veredito not in VEREDITOS:
        print(f"--veredito deve ser um de {VEREDITOS}", file=sys.stderr)
        return 1
    if resultado == "falha" and not arg("--erro"):
        print("falha sem --erro: o disjuntor usa a mensagem para ver repetição", file=sys.stderr)
        return 1
    e = {
        "ts": agora().isoformat(timespec="seconds"),
        "loop": lid,
        "resultado": resultado,
        "resumo": resumo,
        "plano": arg("--plano"),
        "criterio": arg("--criterio"),
        "evidencia": arg("--evidencia"),
        "veredito": veredito,
        "erro": arg("--erro"),
        "acoes": int(arg("--acoes", "0") or 0),
        "escalacoes": int(arg("--escalacoes", "0") or 0),
        "maquina": os.uname().nodename.split(".")[0],
        "rearme": True if rearme else None,
    }
    e = {k: v for k, v in e.items() if v not in ("", None)}
    p = caminho(loop["log"])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")

    # Poda: diário sem teto vira o arquivo que ninguém abre.
    with open(p, encoding="utf-8") as f:
        linhas = f.readlines()
    if len(linhas) > LOG_MAX:
        with open(p, "w", encoding="utf-8") as f:
            f.writelines(linhas[-LOG_MAX:])

    # Carimbo de última rodada no ESTADO.md (a única linha que o script reescreve ali).
    est = caminho(loop["estado"])
    if os.path.isfile(est):
        with open(est, encoding="utf-8") as f:
            txt = f.read()
        carimbo = f"Última rodada: {e['ts'][:16].replace('T', ' ')} · {resultado} · {resumo[:120]}"
        if re.search(r"^Última rodada:.*$", txt, flags=re.M):
            txt = re.sub(r"^Última rodada:.*$", lambda _: carimbo, txt, count=1, flags=re.M)
        else:
            txt = txt.replace("\n", "\n\n" + carimbo + "\n", 1)
        with open(est, "w", encoding="utf-8") as f:
            f.write(txt)

    c = circuito(reg, loop, ler_log(loop["log"]))
    print(f"registrado: {lid} · {resultado}" + (f" · CIRCUITO ABERTO: {c}" if c else ""))
    return 0


def main() -> int:
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = a[0]
    if cmd == "--validar":
        return validar()
    if cmd == "--status":
        return status()
    if cmd == "--contexto":
        return contexto()
    if cmd == "--checar" and len(a) > 1:
        return checar(a[1])
    if cmd == "--registrar" and len(a) > 1:
        return registrar(a[1])
    if cmd == "--rearmar" and len(a) > 1:
        # Fecha o circuito com a decisão humana escrita no diário. Sem decisão, não rearma.
        decisao = " ".join(a[2:]).strip()
        if len(decisao) < 10:
            print("--rearmar exige a decisão humana escrita (mín. 10 caracteres): o que foi decidido e por quê",
                  file=sys.stderr)
            return 1
        sys.argv = [sys.argv[0], "--registrar", a[1], "--resultado", "escalou", "--veredito", "escalado",
                    "--resumo", "rearmado por humano: " + decisao]
        return registrar(a[1], rearme=True)
    if cmd == "--pausar":
        motivo = " ".join(a[1:]) or "sem motivo escrito"
        with open(PAUSA, "w", encoding="utf-8") as f:
            f.write(f"{agora().isoformat(timespec='seconds')} — {motivo}\n")
        print("pausa geral ativa: todo --checar sai 2 até loops.py --retomar")
        return 0
    if cmd == "--retomar":
        if os.path.exists(PAUSA):
            os.remove(PAUSA)
        print("pausa geral removida")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
