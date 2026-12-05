#!/usr/bin/env python3
r"""Hook UserPromptSubmit: sugere a skill provável para cada pedido.

Por que existe: com dezenas ou centenas de skills na sessão, a maioria aparece só pelo nome e os
gatilhos de cada uma ficam invisíveis; nada obriga o modelo a abrir a certa. Este script lê o
pedido, compara com as frases da `description` das skills próprias e injeta uma linha de contexto
com a rota provável. É sugestão: o modelo continua decidindo.

    python3 <scripts>/sugerir-rota.py --testar "cria a capa desse artigo"   # mostra o placar
    python3 <scripts>/sugerir-rota.py --indice                              # lista as frases indexadas
    (sem argumento)  modo hook: lê o JSON do evento no stdin

Fonte (só as próprias; skill externa não entra, para a sua vencer a concorrente):
    <fonte_skills>/*/SKILL.md   frases entre aspas da `description`, antes do "NÃO use"
                                (ou, sem aspas, a lista depois de "Use para ...")
Opcional: `concorrentes` em <scripts>/sugerir-rota.json = {"minha-skill": "externa-equivalente"}.

Pontuação: uma frase casa quando todas as palavras de conteúdo dela aparecem no pedido.
O peso da frase é a soma do IDF das palavras — palavra que aparece em muitas frases vale pouco.
A skill fica com a melhor frase, mais 30% das outras que também casaram.

Cache em ~/.cache/<agendamento.prefixo>/rotas-indice.json, invalidado pelo mtime das fontes: a
pasta sincronizada pode demorar a entregar arquivo frio e o hook roda a cada mensagem.

Nunca bloqueia nem falha alto: qualquer erro sai com 0 e sem saída. Nada do pedido é
gravado em disco. Só biblioteca padrão, compatível com python3 3.9.
"""
from __future__ import annotations

import glob
import json
import math
import os
import re
import sys
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))


sys.path.insert(0, AQUI)
import harness_config

CFG = harness_config.carregar()
RAIZ = str(CFG.raiz)
CACHE = os.path.join(os.path.expanduser("~"), ".cache", CFG.dados["agendamento"]["prefixo"], "rotas-indice.json")
VERSAO_INDICE = 5

MIN_PALAVRAS = 3          # "sim", "ok, segue" não são pedido de produção
LIMIAR = 2.2              # peso mínimo para sugerir (≈ uma palavra rara ou duas comuns)
MAX_SUGESTOES = 3

# Skill externa equivalente que a própria substitui — citada na sugestão para desempatar.
try:
    with open(os.path.join(AQUI, "sugerir-rota.json"), encoding="utf-8") as _f:
        CONCORRENTES = json.load(_f).get("concorrentes", {})
except (OSError, ValueError):
    CONCORRENTES = {}

STOP = set("""
a o as os um uma uns umas de do da dos das no na nos nas em para pra pro por pelo pela
pelos pelas com sem sobre entre e ou que se como qual quais quando onde quem esse essa
esses essas este esta estes estas isso isto aquele aquela meu minha meus minhas seu sua
nosso nossa nossos nossas ele ela eles elas eu voce voces me te lhe nao sim mais menos
muito pouco ja ainda tambem so ate ao aos the and of to for x y z faz faca cria crie criar
escreve escrever monta montar gera gerar preciso quero queria pode poder vamos vai fazer
sua seu todo toda todos todas cada algum alguma
""".split())

# Forma canônica, aplicada ao pedido e às frases: "mensal" e "mês" viram a mesma palavra.
CANONICA = {
    "mail": "email", "emails": "email", "mensal": "mes", "meses": "mes", "semanal": "semana", "semana": "semana",
    "ig": "instagram", "insta": "instagram", "wp": "wordpress", "reels": "reel", "thumbnail": "capa",
    "ads": "anuncio", "postagem": "post", "publique": "publica", "publicar": "publica", "posta": "publica",
}
# Expansão só do lado do pedido: quem diz "LP" também disse "landing page".
EXPANDE = {
    "lp": ["landing", "page"], "landing": ["lp"], "wordpress": ["site"], "site": ["wordpress"],
}


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def raiz_palavra(p: str) -> str:
    if p in CANONICA:
        return CANONICA[p]
    if len(p) > 4 and (p.endswith("oes") or p.endswith("aes")):
        p = p[:-3] + "ao"
    elif len(p) > 3 and p.endswith("s") and not p.endswith("ss"):
        p = p[:-1]
    return CANONICA.get(p, p)


def palavras(texto: str) -> list:
    return [raiz_palavra(p) for p in normalizar(texto).split() if p not in STOP and len(p) > 1]


def palavras_do_pedido(texto: str) -> set:
    base = set(palavras(texto))
    for p in list(base):
        for s in EXPANDE.get(p, []):
            base.add(raiz_palavra(s))
    return base


# ---------------------------------------------------------------- leitura das fontes

def ler(caminho: str) -> str:
    try:
        with open(caminho, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def frontmatter(texto: str) -> dict:
    """Parser mínimo: chave: valor, listas JSON e blocos dobrados (>- / |)."""
    m = re.match(r"^---\n(.*?)\n---", texto, re.S)
    if not m:
        return {}
    campos, chave, bloco = {}, None, []
    for linha in m.group(1).split("\n"):
        if chave and (linha.startswith(" ") or linha == ""):
            bloco.append(linha.strip())
            continue
        if chave:
            campos[chave] = " ".join(b for b in bloco if b)
            chave, bloco = None, []
        mm = re.match(r"^([A-Za-z_]+):\s*(.*)$", linha)
        if not mm:
            continue
        k, v = mm.group(1), mm.group(2).strip()
        if v in (">-", ">", "|", "|-"):
            chave, bloco = k, []
        else:
            campos[k] = v.strip('"')
    if chave:
        campos[chave] = " ".join(b for b in bloco if b)
    return campos


def lista_gatilhos(valor: str) -> list:
    try:
        v = json.loads(valor)
        return [str(x) for x in v] if isinstance(v, list) else []
    except (ValueError, TypeError):
        return [x.strip(" \"'") for x in valor.strip("[]").split(",") if x.strip()]


def frases_da_descricao(desc: str) -> list:
    corte = re.split(r"\bN[ÃA]O\s+(?:use|usar)\b|\bNão\s+usar\b|\bNão\s+use\b", desc, maxsplit=1)[0]
    achadas = re.findall(r"[\"“]([^\"”]{3,80})[\"”]", corte)
    if achadas:
        return achadas
    m = re.search(r"\bUse (?:para|quando)\s+(.*)", corte, re.S)
    if m:
        return [p.strip() for p in re.split(r",|;| ou ", m.group(1)) if len(p.strip()) > 3][:12]
    return []


def fontes() -> list:
    return sorted(glob.glob(os.path.join(str(CFG.p("fonte_skills")), "*", "SKILL.md")))


def assinatura(arquivos: list) -> str:
    m, n = 0.0, 0
    for a in arquivos:
        try:
            m = max(m, os.stat(a).st_mtime)
            n += 1
        except OSError:
            pass
    return f"v{VERSAO_INDICE}:{n}:{m:.0f}"


def construir_indice(arquivos: list) -> dict:
    alvos = {}
    for arq in arquivos:
        fm = frontmatter(ler(arq))
        if not fm:
            continue
        sid = fm.get("name") or os.path.basename(os.path.dirname(arq))
        frases = frases_da_descricao(fm.get("description", ""))
        if frases:
            alvos.setdefault(sid, {"familia": "", "agente": "", "origem": "propria", "frases": []})["frases"] += frases

    # skills-meta não são rota de produção
    for fora in ("roteador-de-skills", "skill-creator", "descoberta"):
        alvos.pop(fora, None)

    contagem = {}
    for alvo in alvos.values():
        tokens_frases = []
        for f in alvo["frases"]:
            t = sorted(set(palavras(f)))
            # "o que vamos fazer esse mês" vira só "mês": frase longa reduzida a uma palavra não é sinal
            if len(t) == 1 and len(normalizar(f).split()) >= 4:
                continue
            if t:
                tokens_frases.append({"texto": f, "t": t})
        alvo["frases"] = tokens_frases
        for tf in tokens_frases:
            for t in tf["t"]:
                contagem[t] = contagem.get(t, 0) + 1
    total = max(1, sum(len(a["frases"]) for a in alvos.values()))
    idf = {t: round(math.log(1 + total / c), 3) for t, c in contagem.items()}
    return {"alvos": alvos, "idf": idf}


def carregar_indice() -> dict:
    arquivos = fontes()
    ass = assinatura(arquivos)
    try:
        with open(CACHE, encoding="utf-8") as f:
            dado = json.load(f)
        if dado.get("assinatura") == ass:
            return dado
    except (OSError, ValueError):
        pass
    dado = construir_indice(arquivos)
    dado["assinatura"] = ass
    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        tmp = CACHE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dado, f, ensure_ascii=False)
        os.replace(tmp, CACHE)
    except OSError:
        pass
    return dado


# ---------------------------------------------------------------- pontuação

def pontuar(pedido: str, indice: dict) -> list:
    ped = palavras_do_pedido(pedido)
    idf = indice["idf"]
    placar = []
    for sid, alvo in indice["alvos"].items():
        casadas = []
        for tf in alvo["frases"]:
            if all(t in ped for t in tf["t"]):
                casadas.append((sum(idf.get(t, 1.0) for t in tf["t"]), tf["texto"]))
        if not casadas:
            continue
        casadas.sort(key=lambda c: (-c[0], len(c[1])))
        nota = casadas[0][0] + 0.3 * sum(c[0] for c in casadas[1:3])
        placar.append({"skill": sid, "nota": round(nota, 2), "frase": casadas[0][1],
                       "familia": alvo["familia"], "agente": alvo["agente"], "origem": alvo["origem"]})
    placar.sort(key=lambda x: -x["nota"])
    return placar


def deve_ignorar(pedido: str) -> bool:
    p = pedido.strip()
    if not p or p.startswith("/") or p.startswith("<"):
        return True
    return len(normalizar(p).split()) < MIN_PALAVRAS


def descrever(item: dict) -> str:
    if item["familia"]:
        agente = item["agente"] + " · " if item["agente"] and item["agente"] != item["skill"] else ""
        cab = f"{item['familia']} → {agente}{item['skill']}"
    else:
        cab = f"skill {item['skill']}"
    return f"{cab} (sinal: \"{item['frase']}\")"


def sugestao(pedido: str, indice: dict) -> str:
    if deve_ignorar(pedido):
        return ""
    placar = [p for p in pontuar(pedido, indice) if p["nota"] >= LIMIAR]
    if not placar:
        return ""
    topo = placar[0]
    outras = [p for p in placar[1:MAX_SUGESTOES] if p["nota"] >= topo["nota"] * 0.6]
    linhas = [f"Rota provável (hook sugerir-rota): {descrever(topo)}."]
    if outras:
        linhas.append("Também casou: " + " · ".join(descrever(o) for o in outras) + ".")
    conc = CONCORRENTES.get(topo["skill"])
    if conc:
        linhas.append(f"A skill própria vence a externa equivalente ({conc}).")
    linhas.append("Se for pedido de produção, abra a skill sugerida antes de produzir; se não for, ignore esta linha.")
    return " ".join(linhas)


# ---------------------------------------------------------------- entrada

def modo_hook() -> None:
    try:
        ev = json.loads(sys.stdin.read() or "{}")
        texto = sugestao(ev.get("prompt") or "", carregar_indice())
    except Exception:
        return
    if texto:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": texto}}, ensure_ascii=False))


def main() -> None:
    args = sys.argv[1:]
    if not args:
        modo_hook()
        return
    indice = carregar_indice()
    if args[0] == "--indice":
        for sid, a in sorted(indice["alvos"].items()):
            print(f"{sid:28} {a['familia'] or '(própria)':28} {len(a['frases']):3} frases")
        return
    if args[0] == "--testar":
        for pedido in args[1:]:
            print(f"> {pedido}")
            for p in pontuar(pedido, indice)[:4]:
                print(f"   {p['nota']:5.2f}  {p['skill']:24} {p['familia']:24} \"{p['frase']}\"")
            print("   → " + (sugestao(pedido, indice) or "(sem sugestão)"))
        return
    print(__doc__)


if __name__ == "__main__":
    main()
