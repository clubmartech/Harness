#!/usr/bin/env python3
"""utm.py — padrão de UTM do projeto: gerar, validar, prever o canal do GA4 e registrar por ação.

Regra: skill `padrao-de-utm` (<fonte_skills>/padrao-de-utm/SKILL.md). Dados:
  references/biblioteca-utm.json  CÓPIA da biblioteca do gerador publicado (fonte: o repositório das ferramentas,
                                  a variável UTM_BIBLIOTECA_FONTE aponta o arquivo). Não edite a cópia: edite a fonte e rode
                                  `utm.py sincronizar`.
  references/combinacoes.json     o subconjunto que ESTE projeto usa, por canal, com o canal do GA4 esperado.
  <raiz>/utm-registro-de-campanhas.csv (ou a variável UTM_REGISTRO)   uma linha por URL publicada, por ação.

Uso:
  utm.py canal <origem> <midia> [--campanha X]          canal previsto do GA4 e por quê
  utm.py gerar --url URL --canal CANAL --campanha ACAO --conteudo POSICAO [--origem O --midia M] [--termo T]
               [--registrar --onde "peça ou arquivo"]
  utm.py validar <arquivo|url> [...] [--interno]        confere todo link com utm_ (--interno: o arquivo é página do
                                                        próprio site, então link para o próprio domínio NÃO pode ter UTM)
  utm.py sincronizar [--de caminho/biblioteca-utm.json] copia a biblioteca do gerador para a skill
  utm.py verificar                                      checagem para o doctor (linhas "  ✓", "  -", "  !")

A previsão de canal reproduz App.ga4.canal() do gerador (regras de support.google.com/analytics/answer/9756891).
Só biblioteca padrão do Python.
"""
import sys
sys.dont_write_bytecode = True

import argparse
import csv
import glob
import hashlib
import json
import os
import re
import shutil
import time
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode, quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_config

CFG = harness_config.carregar()
RAIZ = CFG.raiz
REFS = CFG.p("fonte_skills") / "padrao-de-utm" / "references"
BIB = REFS / "biblioteca-utm.json"
COMB = REFS / "combinacoes.json"
REGISTRO = Path(os.environ.get("UTM_REGISTRO") or (RAIZ / "utm-registro-de-campanhas.csv"))
CAMPOS_REGISTRO = ["data", "acao", "canal", "origem", "midia", "conteudo", "termo", "url_destino", "url_final", "canal_ga4", "onde"]
CAMPANHA_OK = re.compile(r"^(\d{4}-\d{2}-[a-z0-9][a-z0-9-]*|perene-[a-z0-9][a-z0-9-]*|[a-z0-9][a-z0-9-]*-\d{4}-\d{2}-\d{2})$")


class Erro(Exception):
    pass


# ------------------------------------------------------------------ normalização

def normalizar(t: str) -> str:
    """Igual a App.utils.normalizarTexto do gerador: sem acento, minúsculas, hífen, só [a-z0-9-]."""
    t = unicodedata.normalize("NFD", str(t or ""))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower().strip()
    t = re.sub(r"[\s_]+", "-", t)
    t = re.sub(r"[^a-z0-9-]", "", t)
    return re.sub(r"-{2,}", "-", t).strip("-")


# ------------------------------------------------------------------ dados

def _json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Erro("não existe: %s" % p)
    except json.JSONDecodeError as e:
        raise Erro("JSON inválido em %s: %s" % (p.name, e))


def biblioteca():
    d = _json(BIB)
    origens = {o["origem"]: o for o in d.get("origens", [])}
    return d, origens, d.get("midias", {})


def combinacoes():
    return _json(COMB)


def _legado(origem_obj=None, midia_slug=None, midias=None):
    if origem_obj is not None and str(origem_obj.get("group", "")).lower().startswith("legado"):
        return True
    if midia_slug and midias is not None:
        uso = str((midias.get(midia_slug) or {}).get("uso", "")).lower()
        return uso.startswith("legado")
    return False


# ------------------------------------------------------------------ GA4 (paridade com App.ga4.canal)

_SETS = None


def _listas():
    global _SETS
    if _SETS is None:
        d, _, _ = biblioteca()
        g = d.get("ga4_fontes") or d.get("ga4") or {}
        _SETS = {k: set(g.get(k, [])) for k in ("search", "social", "video", "shopping")}
    return _SETS


def canal_ga4(source, medium, campaign=""):
    s, m, c = (str(x or "").strip().lower() for x in (source, medium, campaign))
    if not s or not m:
        return "", ""
    L = _listas()
    pago = re.compile(r"^(.*cp.*|ppc|retargeting|paid.*)$")
    shop = re.compile(r"^(.*(([^a-df-z]|^)shop|shopping).*)$")
    email = re.compile(r"^(email|e-mail|e_mail|e mail)$")
    if s == "(direct)" and m in ("(not set)", "(none)"):
        return "Direct", "acesso direto"
    if "cross-network" in c:
        return "Cross-network", 'o nome da campanha contém "cross-network"'
    if (s in L["shopping"] or shop.match(c)) and pago.match(m):
        return "Paid Shopping", 'loja ou campanha com "shop" e mídia paga'
    if s in L["search"] and pago.match(m):
        return "Paid Search", "%s é buscador na lista do GA4 e %s é mídia paga" % (s, m)
    if s in L["social"] and pago.match(m):
        return "Paid Social", "%s é rede social na lista do GA4 e %s é mídia paga" % (s, m)
    if s in L["video"] and pago.match(m):
        return "Paid Video", "%s é site de vídeo na lista do GA4 e %s é mídia paga" % (s, m)
    if m in ("display", "banner", "expandable", "interstitial", "cpm"):
        return "Display", "%s é mídia de display" % m
    if pago.match(m):
        return "Paid Other", "%s é mídia paga, mas %s não está nas listas de busca, social, vídeo ou shopping do GA4" % (m, s)
    if s in L["shopping"] or shop.match(c):
        return "Organic Shopping", 'loja ou campanha com "shop"'
    if s in L["social"] or m in ("social", "social-network", "social-media", "sm", "social network", "social media"):
        return "Organic Social", ("%s é rede social na lista do GA4" % s) if s in L["social"] else ('a mídia "%s" vale como social' % m)
    if s in L["video"] or re.match(r"^(.*video.*)$", m):
        return "Organic Video", ("%s é site de vídeo na lista do GA4" % s) if s in L["video"] else ('a mídia "%s" contém "video"' % m)
    if s in L["search"] or m == "organic":
        return "Organic Search", ("%s é buscador na lista do GA4" % s) if s in L["search"] else "a mídia é organic"
    if m == "ai-assistant":
        return "AI Assistant", "a mídia é ai-assistant"
    if m in ("referral", "app", "link"):
        return "Referral", "a mídia %s é referência" % m
    if email.match(s) or email.match(m):
        return "Email", "a origem é email" if email.match(s) else "a mídia é email"
    if m == "affiliate":
        return "Affiliates", "a mídia é affiliate"
    if m == "audio":
        return "Audio", "a mídia é audio"
    if s == "sms" or m == "sms":
        return "SMS", "origem ou mídia sms"
    if m.endswith("push") or "mobile" in m or "notification" in m or s == "firebase":
        return "Mobile Push Notifications", "mídia de notificação"
    return "Unassigned", "nenhuma regra do GA4 reconhece %s + %s" % (s, m)


# ------------------------------------------------------------------ checagem de um link

def _dominio(host):
    host = (host or "").lower()
    return host[4:] if host.startswith("www.") else host


def checar_url(url, interno=False):
    """Devolve (erros, avisos, info) de um link com UTM."""
    erros, avisos = [], []
    _, origens, midias = biblioteca()
    comb = combinacoes()
    proprios = {d.lower() for d in comb.get("dominios_proprios", [])}
    partes = urlsplit(url)
    q = dict(parse_qsl(partes.query, keep_blank_values=True))
    utm = {k: v for k, v in q.items() if k.startswith("utm_")}
    if not utm:
        return erros, avisos, {}
    dom = _dominio(partes.hostname)
    if interno and dom in proprios:
        erros.append("link interno com UTM (%s): no GA4 isso abre sessão nova e apaga a origem real — meça o clique por evento" % dom)
    src, med, camp = utm.get("utm_source", ""), utm.get("utm_medium", ""), utm.get("utm_campaign", "")
    for k in ("utm_source", "utm_medium", "utm_campaign"):
        if not utm.get(k):
            erros.append("falta %s" % k)
    if src in ("site", "website", "blog", "interno") and dom in proprios:
        erros.append("utm_source=%s apontando para o próprio domínio: parece link interno" % src)
    for k, v in utm.items():
        if k in ("utm_source", "utm_medium"):
            if v != v.lower() or not re.match(r"^[a-z0-9._-]+$", v or "x"):
                erros.append("%s=%s fora do formato (minúsculas, sem acento, sem espaço)" % (k, v))
        elif v and v != normalizar(v):
            erros.append("%s=%s não está normalizado (seria %s)" % (k, v, normalizar(v)))
    o = origens.get(src)
    if src and o is None:
        erros.append("origem %s não existe na biblioteca" % src)
    elif o is not None:
        if med and med not in o.get("medias", []):
            erros.append("mídia %s não está na biblioteca para a origem %s" % (med, src))
        if _legado(o) or _legado(midia_slug=med, midias=midias):
            avisos.append("%s + %s é legado na biblioteca: %s" % (src, med, (o.get("nota") or (midias.get(med) or {}).get("uso", "")).strip()))
    if camp and not CAMPANHA_OK.match(camp):
        avisos.append("campanha %s fora do padrão (aaaa-mm-acao · perene-acao · serie-aaaa-mm-dd)" % camp)
    for proib in ("shop", "cross-network"):
        if proib in camp:
            avisos.append('campanha contém "%s": o GA4 pode trocar o canal por causa disso' % proib)
    conteudo = utm.get("utm_content", "")
    conhecidos = {c["slug"] for c in (biblioteca()[0].get("conteudos") or [])}
    if conteudo and conhecidos and not _preset(conteudo, conhecidos):
        avisos.append("utm_content=%s não é um preset da biblioteca (posição do link)" % conteudo)
    canal, motivo = canal_ga4(src, med, camp)
    if canal in ("Unassigned", "Paid Other"):
        avisos.append("canal previsto do GA4: %s (%s)" % (canal, motivo))
    return erros, avisos, {"canal_ga4": canal, "motivo": motivo, "utm": utm}


def _preset(conteudo, conhecidos):
    """Conteúdo é preset da biblioteca, direto ou com o sufixo de teste A/B (-a, -b)."""
    return conteudo in conhecidos or re.sub(r"-[ab]$", "", conteudo) in conhecidos


def montar_url(destino, origem, midia, campanha, conteudo="", termo=""):
    partes = urlsplit(destino)
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise Erro("URL de destino inválida: %s" % destino)
    base = [(k, v) for k, v in parse_qsl(partes.query, keep_blank_values=True) if not k.startswith("utm_")]
    utm = [("utm_source", origem.lower()), ("utm_medium", midia.lower()), ("utm_campaign", normalizar(campanha))]
    if conteudo:
        utm.append(("utm_content", normalizar(conteudo)))
    if termo:
        utm.append(("utm_term", normalizar(termo)))
    query = urlencode(base + utm, quote_via=quote, safe="-_.~")
    return urlunsplit((partes.scheme, partes.netloc, partes.path or "/", query, partes.fragment))


# ------------------------------------------------------------------ comandos

def cmd_canal(a):
    c, m = canal_ga4(a.origem, a.midia, a.campanha or "")
    print("%s — %s" % (c, m))


def cmd_gerar(a):
    comb = combinacoes()
    canais = comb.get("canais", {})
    if a.canal not in canais:
        raise Erro("canal %s não existe em combinacoes.json (canais: %s)" % (a.canal, ", ".join(sorted(canais))))
    cdef = canais[a.canal]
    if cdef.get("sem_utm"):
        raise Erro("canal %s não leva UTM: %s" % (a.canal, cdef["sem_utm"]))
    pares = cdef.get("pares", [])
    if a.origem or a.midia:
        par = next((p for p in pares if p["origem"] == a.origem and p["midia"] == a.midia), None)
        if par is None:
            raise Erro("%s + %s não está entre os pares do canal %s: %s" % (a.origem, a.midia, a.canal,
                       "; ".join("%s+%s" % (p["origem"], p["midia"]) for p in pares)))
    else:
        par = next((p for p in pares if p.get("padrao")), pares[0] if pares else None)
        if par is None:
            raise Erro("canal %s sem pares definidos" % a.canal)
    campanha = normalizar(a.campanha)
    if not CAMPANHA_OK.match(campanha):
        raise Erro("campanha %s fora do padrão: aaaa-mm-<acao> · perene-<acao> · <serie>-aaaa-mm-dd" % campanha)
    url = montar_url(a.url, par["origem"], par["midia"], campanha, a.conteudo, a.termo or "")
    erros, avisos, info = checar_url(url)
    if erros:
        raise Erro("; ".join(erros))
    print(url)
    print("canal previsto do GA4: %s (%s)" % (info["canal_ga4"], info["motivo"]), file=sys.stderr)
    for av in avisos:
        print("aviso: " + av, file=sys.stderr)
    if par.get("canal_ga4") and par["canal_ga4"] != info["canal_ga4"]:
        print("aviso: o canal esperado para este par era %s" % par["canal_ga4"], file=sys.stderr)
    if a.registrar:
        registrar(dict(data=time.strftime("%Y-%m-%d"), acao=campanha, canal=a.canal, origem=par["origem"], midia=par["midia"],
                       conteudo=normalizar(a.conteudo), termo=normalizar(a.termo or ""), url_destino=a.url, url_final=url,
                       canal_ga4=info["canal_ga4"], onde=a.onde or ""))
        print("registrado em %s" % REGISTRO.name, file=sys.stderr)


def registrar(linha):
    novo = not REGISTRO.exists()
    if not novo:
        with REGISTRO.open(encoding="utf-8", newline="") as f:
            if any(r.get("url_final") == linha["url_final"] for r in csv.DictReader(f)):
                print("já estava no registro (mesma URL final)", file=sys.stderr)
                return
    REGISTRO.parent.mkdir(parents=True, exist_ok=True)
    with REGISTRO.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS_REGISTRO)
        if novo:
            w.writeheader()
        w.writerow(linha)


URL_RE = re.compile(r"https?://[^\s\"'<>`)\]]+")


def cmd_validar(a):
    urls, modelos = [], 0
    for alvo in a.alvos:
        if alvo.startswith(("http://", "https://")):
            urls.append(("(argumento)", alvo))
            continue
        p = Path(alvo)
        arquivos = [p] if p.is_file() else [x for x in p.rglob("*") if x.is_file() and x.suffix.lower() in (".html", ".htm", ".md", ".txt", ".csv", ".json")]
        for f in arquivos:
            try:
                t = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for m in re.finditer(r"https?://[^\s\"'<>`)]+", t.replace("&amp;", "&")):
                u = m.group(0).rstrip(".,;")
                if "utm_" not in u:
                    continue
                if "[" in u or "{{" in u or "{%" in u:
                    modelos += 1  # link de modelo com variável a preencher: confere-se depois de preenchido
                    continue
                urls.append((str(f), u))
    n_err = n_av = 0
    for origem, u in urls:
        erros, avisos, info = checar_url(u, interno=a.interno)
        if erros or avisos:
            print("%s\n  %s" % (origem, u))
        for e in erros:
            print("  ! " + e)
        for av in avisos:
            print("  - " + av)
        n_err += len(erros)
        n_av += len(avisos)
    print("%d link(s) com UTM · %d erro(s) · %d aviso(s)%s" % (len(urls), n_err, n_av,
          (" · %d link(s) de modelo com variável, não conferidos" % modelos) if modelos else ""))
    return 1 if n_err else 0


def _candidatos_fonte():
    """Arquivo da biblioteca do gerador publicado, fora da skill: UTM_BIBLIOTECA_FONTE (opcional)."""
    env = os.environ.get("UTM_BIBLIOTECA_FONTE")
    return [Path(env)] if env and Path(env).is_file() else []


def _fonte(explicita=None):
    if explicita:
        return Path(explicita)
    cands = []
    for p in _candidatos_fonte():
        try:
            cands.append((json.loads(p.read_text(encoding="utf-8")).get("versao", ""), p))
        except Exception:
            pass
    return max(cands)[1] if cands else None


def cmd_sincronizar(a):
    f = _fonte(a.de)
    if f is None or not f.exists():
        raise Erro("não achei a biblioteca do gerador. Passe --de <caminho> ou defina UTM_BIBLIOTECA_FONTE")
    json.loads(f.read_text(encoding="utf-8"))
    REFS.mkdir(parents=True, exist_ok=True)
    tmp = BIB.with_suffix(".json.novo")
    shutil.copyfile(f, tmp)
    os.replace(tmp, BIB)
    print("ok: cópia atualizada de %s (versão %s)" % (f, _json(BIB).get("versao")))


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cmd_verificar(_a):
    prob = 0
    def bang(msg):
        nonlocal prob
        prob += 1
        print("  ! " + msg)
    try:
        d, origens, midias = biblioteca()
        comb = combinacoes()
    except Erro as e:
        print("  ! " + str(e))
        return 1
    f = _fonte()
    if f is None:
        print("  - biblioteca do gerador fora de alcance nesta máquina: cópia da skill não comparada (versão %s)" % d.get("versao"))
    elif _sha(f) != _sha(BIB):
        bang("cópia da biblioteca na skill (versão %s) difere do gerador (%s, versão %s): python3 <scripts>/utm.py sincronizar"
             % (d.get("versao"), f.parent.name, json.loads(f.read_text(encoding="utf-8")).get("versao")))
    conhecidos = {c["slug"] for c in (d.get("conteudos") or [])}
    n_pares = 0
    for nome, c in comb.get("canais", {}).items():
        for p in c.get("pares", []):
            n_pares += 1
            o = origens.get(p["origem"])
            if o is None:
                bang("%s: origem %s não existe na biblioteca do gerador" % (nome, p["origem"]))
                continue
            if p["midia"] not in o.get("medias", []):
                bang("%s: %s + %s não existe na biblioteca do gerador (acrescente lá e sincronize)" % (nome, p["origem"], p["midia"]))
                continue
            if _legado(o) or _legado(midia_slug=p["midia"], midias=midias):
                bang("%s: %s + %s é legado na biblioteca" % (nome, p["origem"], p["midia"]))
            prev, _ = canal_ga4(p["origem"], p["midia"], "2026-01-teste")
            if p.get("canal_ga4") and prev != p["canal_ga4"]:
                bang("%s: %s + %s cai em %s no GA4, não em %s" % (nome, p["origem"], p["midia"], prev, p["canal_ga4"]))
        for ct in c.get("conteudos", []):
            if conhecidos and not _preset(ct, conhecidos):
                bang("%s: conteúdo %s não é preset da biblioteca do gerador" % (nome, ct))
    if not conhecidos:
        print("  - biblioteca sem presets de conteúdo: conteúdos dos canais não conferidos")
    if REGISTRO.exists():
        with REGISTRO.open(encoding="utf-8", newline="") as fh:
            r = csv.DictReader(fh)
            if r.fieldnames != CAMPOS_REGISTRO:
                bang("registro de campanhas com colunas diferentes do padrão: %s" % REGISTRO.name)
            else:
                for i, linha in enumerate(r, 2):
                    erros, _, _ = checar_url(linha["url_final"])
                    for e in erros:
                        bang("registro, linha %d: %s" % (i, e))
    if prob == 0:
        print("  ✓ UTM: %d par(es) por canal conferidos contra a biblioteca (versão %s) e o canal previsto do GA4" % (n_pares, d.get("versao")))
    return 1 if prob else 0


def main():
    ap = argparse.ArgumentParser(prog="utm.py", description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("canal"); s.add_argument("origem"); s.add_argument("midia"); s.add_argument("--campanha"); s.set_defaults(f=cmd_canal)
    s = sp.add_parser("gerar")
    for n in ("--url", "--canal", "--campanha", "--conteudo"):
        s.add_argument(n, required=True)
    for n in ("--origem", "--midia", "--termo", "--onde"):
        s.add_argument(n)
    s.add_argument("--registrar", action="store_true"); s.set_defaults(f=cmd_gerar)
    s = sp.add_parser("validar"); s.add_argument("alvos", nargs="+"); s.add_argument("--interno", action="store_true"); s.set_defaults(f=cmd_validar)
    s = sp.add_parser("sincronizar"); s.add_argument("--de"); s.set_defaults(f=cmd_sincronizar)
    sp.add_parser("verificar").set_defaults(f=cmd_verificar)
    a = ap.parse_args()
    try:
        return a.f(a) or 0
    except Erro as e:
        print("utm: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
