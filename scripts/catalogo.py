#!/usr/bin/env python3
"""Inventário e validação da camada de IA do projeto.

Duas coisas que o doctor.sh não fazia:

  --validar   confere se todo caminho que uma skill manda abrir existe de verdade
              (a skill errada é seguida com confiança — caminho quebrado é defeito,
              não detalhe).

  --gerar     escreve o catálogo gerado (`catalogo_gerado` do config) com id, caminho, peso em KB e
              tokens, e o grafo: quem cita e **quem é citado por**. Skill de domínio
              com "citada por 0" é órfã: cobra description em toda sessão e nenhuma
              cadeia de trabalho leva a ela.

O grafo é DERIVADO do texto (a convenção "Conecta com" nomeia as skills pelo id),
não declarado em campo de frontmatter. Campo declarado envelhece e passa a mentir;
grafo derivado não consegue.

Os caminhos vêm de harness.config.json (ver harness_config.py).

Uso:  python3 <scripts>/catalogo.py --validar
      python3 <scripts>/catalogo.py --gerar
"""

import json
import subprocess
import os
import re
import sys
import datetime
from pathlib import Path
from urllib.parse import unquote

sys.dont_write_bytecode = True
from sonda_caminhos import SondaCaminhos
import harness_config

# ------------------------------------------------------------ raiz do projeto
# Nunca fixar /Users/...: o projeto monta em usuário e máquina diferentes. A raiz e todos os
# caminhos vêm de harness.config.json (PROJETO_RAIZ e HARNESS_CONFIG se sobrepõem).

CFG = harness_config.carregar()


def achar_raiz() -> Path:
    return CFG.raiz


def _areas_declaradas(raiz: Path) -> tuple:
    """As áreas vêm do arquivo `areas` do config (padrão ia/AREAS.json), não de uma tupla fixa aqui.

    Declaração que só existe em código não é conferível por quem lê o projeto. Sem o arquivo,
    as áreas são opcionais: só o diretório da camada de IA entra.
    """
    fonte = CFG.p("areas")
    if not fonte.exists():
        return (CFG.rel("ai_dir"),)
    nomes = [a["nome"] for a in json.loads(fonte.read_text(encoding="utf-8")).get("areas", [])]
    return tuple(nomes) + (CFG.rel("ai_dir"),)


RAIZ = achar_raiz()
AI = CFG.p("ai_dir")
SKILLS = CFG.p("skills")
PROPRIAS = CFG.p("fonte_skills")
EXTERNAS = CFG.p("fonte_externas")
AREAS = _areas_declaradas(RAIZ)

# Relatórios são registro datado: caminho que era verdadeiro em 06/09 e mudou depois
# é história, não defeito. Fora da validação e fora do grafo, de propósito.
IGNORAR_DIR = ("relatorios",)

# Catálogos listam todo mundo por definição — contá-los como citação transformaria
# toda skill em "citada por 1" e esconderia exatamente a órfã que se quer achar.
IGNORAR_ARQ = ("CATALOGO-GERADO.md",)

PLACEHOLDER = re.compile(r"[<>{}*$?…]|AAAA|\bslug\b|\bNNN\b|\.\.\.")

# Crase em prosa às vezes envolve um comando inteiro (`python3 ia/scripts/catalogo.py --gerar`).
# O caminho lá dentro vale conferir; o executável e as flags, não. Caminho de projeto pode ter
# espaço no nome (`Minha Pasta/`), então não dá para partir no espaço.
COMANDOS = {"python3", "python", "bash", "sh", "zsh", "cd", "ls", "cat", "open", "grep",
            "rg", "rsync", "cp", "mv", "find", "sed", "awk", "head", "tail", "wc", "wp",
            "ssh", "node", "npm", "npx", "git", "chmod", "diff", "code", "source"}


def so_o_caminho(alvo: str) -> str:
    partes = alvo.split()
    while partes and partes[0].strip("\"'") in COMANDOS:
        partes.pop(0)
    # `python3 ia/ferramenta/cli.py doctor`: o caminho é o primeiro token com barra;
    # o que vem depois é subcomando, não parte do caminho
    if partes and len(partes) > 1 and partes[0].strip("\"'").endswith((".py", ".sh")):
        return partes[0].strip("\"'")
    alvo = " ".join(partes)
    return re.sub(r"\s+-{1,2}[A-Za-z].*$", "", alvo).strip().strip("\"'")


def excecoes() -> dict:
    """Caminhos citados de propósito sem existir — cada um com motivo escrito."""
    f = Path(__file__).parent / "caminhos-ausentes.txt"
    fora = {}
    if not f.exists():
        return fora
    for linha in f.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        caminho, _, motivo = linha.partition("#")
        fora[caminho.strip()] = motivo.strip()
    return fora


EXCECOES = excecoes()


def _sob(p: Path, base: Path) -> bool:
    try:
        p.relative_to(base)
        return True
    except ValueError:
        return False


def docs(incluir_relatorios=False):
    for p in sorted(AI.rglob("*.md")):
        rel = p.relative_to(AI)
        if not incluir_relatorios and rel.parts and rel.parts[0] in IGNORAR_DIR:
            continue
        # Arquivos preservados como histórico não são instrução operacional.
        if any(part in ("historico", "_historico", "_arquivo") or part.startswith("_pendentes-") for part in rel.parts):
            continue
        # Patch proposto cita trecho de outro arquivo: link relativo ali resolve a partir do alvo,
        # não da proposta. Quem confere se o patch casa é o propostas.py --validar (doctor 4d2).
        if _sob(p, CFG.p("propostas") / "patches"):
            continue
        if p.name in IGNORAR_ARQ:
            continue
        yield p


# ------------------------------------------------------------------- validação

def resolver(bruto: str, arquivo: Path, de_link: bool):
    """Devolve (caminho_absoluto, rotulo) ou None quando não é para checar.

    As duas notações resolvem de formas diferentes, e confundi-las produz
    falso positivo em massa:

    * **entre crases** o caminho é escrito a partir da raiz do projeto (`<área>/...`).
      Nome de arquivo solto em prosa (`INDICE.md`) é *nome*, não caminho — não se confere.
    * **destino de link markdown** é relativo ao próprio arquivo (`../../roles/...`).
    """
    alvo = bruto.strip().strip("`").rstrip(".,;:)")
    if not de_link:
        alvo = so_o_caminho(alvo)
    if not alvo or PLACEHOLDER.search(alvo):
        return None
    if alvo.startswith(("http://", "https://", "mailto:", "#", "~/", "/")):
        return None

    if de_link:
        if not alvo.endswith((".md", ".py", ".sh", ".css", ".json", ".sql", ".txt", "/")):
            return None
        # Não faça resolve/stat no processo principal: um link em volume sob demanda
        # pode bloquear no File Provider. A sonda segue symlinks com limite de tempo.
        return (arquivo.parent / alvo, alvo)

    # notação de documento: exige barra — sem ela é nome de arquivo, não caminho
    if "/" not in alvo:
        return None
    if alvo.split("/", 1)[0] in AREAS:
        return (RAIZ / alvo, alvo)
    return None


def texto_operacional(arquivo, adaptacoes):
    texto = arquivo.read_text(encoding="utf-8", errors="replace")
    for antigo, novo in adaptacoes.get(str(arquivo.relative_to(RAIZ)), []):
        texto = texto.replace(antigo, novo)
    return texto


def validar() -> int:
    faltando, inconclusivos = [], []
    n_docs = 0
    adaptacoes = {}
    arq_contratos = CFG.p("contratos_skills")
    if arq_contratos.is_file():   # contratos entre skills são opcionais
        contratos = json.loads(arq_contratos.read_text(encoding="utf-8"))
        adaptacoes = {s["fonte"]: s.get("substituicoes_runtime", []) for s in contratos["skills"] if s["escopo"] == "externa"}
    with SondaCaminhos() as sonda:
        for f in docs():
            n_docs += 1
            texto = texto_operacional(f, adaptacoes)
            rel = f.relative_to(RAIZ)

            # 1) caminhos citados: entre crases, e destino de link markdown
            # linha de citação (`> `) é exemplo do padrão, não caminho desta pasta:
            # o README de Roles mostra como uma SKILL.md linka a regra, com a profundidade
            # relativa da skill. Conferir isso contra o README dá falso positivo.
            # Histórico é registro datado, assim como Relatorios/: um endereço
            # antigo não é instrução operacional vigente. Volte a conferir no
            # próximo título de nível 1/2, se houver conteúdo depois do histórico.
            vigente = re.sub(
                r"^## Histórico[ \t]*\n.*?(?=^#{1,2} |\Z)",
                lambda m: "" if re.search(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|",
                                           m.group(), re.MULTILINE) else m.group(),
                texto, flags=re.MULTILINE | re.DOTALL,
            )
            util = "\n".join(l for l in vigente.splitlines() if not l.lstrip().startswith(">"))
            brutos = [(b, False) for b in re.findall(r"`([^`\n]+)`", util)]
            brutos += [(unquote(m), True) for m in re.findall(r"\]\(([^)\s]+)\)", util)]
            vistos = set()
            for bruto, de_link in brutos:
                r = resolver(bruto, f, de_link)
                if not r:
                    continue
                caminho, rotulo = r
                if rotulo in vistos:
                    continue
                vistos.add(rotulo)
                # Exceção documentada não deve disparar I/O (inclusive sobre segredo
                # deliberadamente não materializado). Não silenciar os demais alvos.
                if rotulo in EXCECOES:
                    continue
                status, motivo = sonda.verificar(caminho)
                if status == "ausente":
                    faltando.append((rel, rotulo))
                elif status == "inconclusivo":
                    inconclusivos.append((rel, rotulo, motivo))


    contagens = {s: sum(1 for resultado in sonda.cache.values() if resultado[0] == s)
                 for s in ("existe", "ausente", "inconclusivo")}
    print(f"  - caminhos: {n_docs} documento(s), {len(sonda.cache)} alvo(s) distintos; "
          f"{contagens['existe']} existente(s), {contagens['ausente']} ausente(s), "
          f"{contagens['inconclusivo']} inconclusivo(s)")
    for rel, rotulo, motivo in inconclusivos:
        print(f"  ! {rel} — caminho NÃO VERIFICADO: {rotulo} ({motivo})")
    for rel, rotulo in faltando:
        print(f"  ! {rel} — caminho citado não existe: {rotulo}")
    if not faltando and not inconclusivos:
        print(f"  ✓ todo caminho citado existe ({n_docs} arquivos conferidos; "
              f"relatorios/ fora — é registro datado)")
    if EXCECOES:
        print(f"  - {len(EXCECOES)} caminho(s) ausente(s) por decisão, em "
              f"{CFG.rel('scripts')}/caminhos-ausentes.txt")

    erros_estado = checar_estado()
    for e in erros_estado:
        print(f"  ! {e}")
    if not erros_estado:
        est = estado()
        n_prova = sum(1 for v in est.values() if v[0] == "prova")
        proxima = min((v[1] for v in est.values() if v[0] == "prova" and v[1] not in ("", "—")),
                      default="—")
        print(f"  ✓ estado das skills declarado ({len(est)} linhas; {n_prova} em prova, "
              f"próxima revisão {proxima})")
    relatar_disparos()
    return len(faltando) + len(erros_estado) + len(inconclusivos)


# ------------------------------------------------------------------ telemetria

def disparos() -> dict:
    """id -> contagem de invocações, lidas do arquivo `disparos` do config.

    Escrito pelo hook PreToolUse (matcher Skill) em .claude/settings.json via
    registrar-disparo.sh. Sem telemetria, a revisão das skills em prova seria por impressão.
    """
    f = CFG.p("disparos")
    contagem, primeira = {}, None
    if not f.exists():
        return {}, None
    for linha in f.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            ev = json.loads(linha)
        except ValueError:
            continue
        s = ev.get("skill")
        if not s:
            continue
        contagem[s] = contagem.get(s, 0) + 1
        ts = ev.get("ts", "")[:10]
        if ts and (primeira is None or ts < primeira):
            primeira = ts
    return contagem, primeira


def relatar_disparos() -> None:
    contagem, primeira = disparos()
    if not contagem:
        print(f"  - sem telemetria de disparo ainda ({CFG.rel('disparos')} vazio ou ausente); "
              "o hook PreToolUse:Skill em .claude/settings.json a alimenta")
        return
    est = estado()
    em_prova = [i for i, v in est.items() if v[0] == "prova"]
    sem_uso = [i for i in em_prova if contagem.get(i, 0) == 0]
    top = sorted(contagem.items(), key=lambda kv: -kv[1])[:5]
    print(f"  ✓ telemetria: {sum(contagem.values())} disparo(s) desde {primeira}; "
          f"mais usadas: " + ", ".join(f"{k} ({v})" for k, v in top))
    if sem_uso:
        print(f"  - em prova sem nenhum disparo desde {primeira}: " + ", ".join(sem_uso))


# ----------------------------------------------------------------------- grafo

def ids_proprios():
    d = PROPRIAS
    if not d.is_dir():
        return []
    return sorted(p.name for p in d.iterdir() if p.is_dir() and not p.name.startswith(("_", ".")))


def eh_catalogo(f: Path) -> bool:
    """README da pasta de skills lista todo mundo — contá-lo esconderia a órfã.

    Gerados também ficam fora: o índice de interfaces (cita todos os contratos) e cada
    `references/interface.md` escrito pelo interfaces.py. Se entrassem na contagem, o catálogo
    mostraria "0 órfãs" em qualquer cenário.
    """
    if f.name == "README.md" and _sob(f, SKILLS):
        return True
    if f == CFG.p("interfaces_md"):
        return True
    return f.name == "interface.md" and f.parent.name == "references"


def estado() -> dict:
    """id -> (estado, revisar_em, evidencia). Ver `estado_skills` no config (padrão ia/skills/_estado.tsv)."""
    f = CFG.p("estado_skills")
    fora = {}
    if not f.exists():
        return fora
    for linha in f.read_text(encoding="utf-8").splitlines():
        if not linha.strip() or linha.lstrip().startswith("#"):
            continue
        partes = linha.split("\t")
        if len(partes) < 4:
            continue
        fora[partes[0].strip()] = (partes[1].strip(), partes[2].strip(), partes[3].strip())
    return fora


def checar_estado() -> list:
    """Skill sem linha, linha sem skill, e revisão vencida — o que faz a data valer."""
    est, ids, hoje = estado(), ids_proprios(), datetime.date.today()
    if not est:
        return []   # o estado é opcional: sem o arquivo, não há data de revisão a cobrar
    erros = []
    rel_estado = CFG.rel("estado_skills")
    for i in ids:
        if i not in est:
            erros.append(f"{i} — sem linha em {rel_estado} (firme ou em prova?)")
    for i in est:
        if i not in ids:
            erros.append(f"_estado.tsv cita `{i}`, que não existe mais em {CFG.rel('fonte_skills')}/")
    for i, (e, quando, _) in est.items():
        if e != "prova" or quando in ("", "—"):
            continue
        try:
            venceu = datetime.date.fromisoformat(quando) < hoje
        except ValueError:
            erros.append(f"{i} — revisar_em inválido em _estado.tsv: {quando}")
            continue
        if venceu:
            erros.append(f"{i} — revisão de skill em prova venceu em {quando}: "
                         "firmar (foi usada) ou aposentar (não foi). Adiar não é opção")
    return erros


def grafo(ids):
    """id -> conjunto de arquivos (fora da própria pasta) que o citam."""
    entra = {i: set() for i in ids}
    for f in docs():
        if eh_catalogo(f):
            continue
        texto = f.read_text(encoding="utf-8", errors="replace")
        alvo = str(f)
        for i in ids:
            if f"/{i}/" in alvo:      # a própria pasta não conta como citação
                continue
            if i in texto:
                entra[i].add(f)
    return entra


def rotulo(f: Path) -> str:
    if _sob(f, PROPRIAS):
        return f.relative_to(PROPRIAS).parts[0]
    if _sob(f, EXTERNAS):
        rel = f.relative_to(EXTERNAS)
        return f"ext:{rel.parts[0] if len(rel.parts) > 1 else rel.stem}"
    return str(f.relative_to(AI))


def peso(p: Path) -> str:
    b = p.stat().st_size
    return f"{b // 1024 or 1}KB ~{max(1, round(b / 4000))}k"


def gerar() -> int:
    ids = ids_proprios()
    entra = grafo(ids)
    est = estado()
    hoje = datetime.date.today().isoformat()
    L = []
    A = L.append

    A("# Catálogo gerado — inventário da camada de IA")
    A("")
    A("> **BLOCO GERADO — não editar à mão.** Produzido por `catalogo.py --gerar` (pasta de scripts do harness).")
    A("> Correção feita aqui se perde na próxima geração: corrija na skill de origem.")
    A("")
    A(f"**Gerado em:** {hoje} · **Fonte:** `{CFG.rel('ai_dir')}/` · **Grafo:** derivado do texto, "
      "não de campo de frontmatter")
    A("")
    A("## Como ler")
    A("")
    A("| Coluna | O que é |")
    A("| --- | --- |")
    A("| **peso** | tamanho do `SKILL.md`. `~Nk` = tokens estimados de carregar o corpo inteiro |")
    A("| **refs** | arquivos em `references/` — carregam **só** quando o corpo manda abrir |")
    A("| **citada por** | quem menciona esta skill pelo id. **0 = órfã**: cobra `description` "
      "em toda sessão e nenhuma cadeia leva a ela |")
    A("| ⚓ | corpo acima de 20KB — tem seção; abra por seção, não inteiro |")
    A("| 🧪 | **em prova**: nasceu por cobertura de tema, sem operação que a exija hoje. "
      "Tem data de revisão em `_estado.tsv` |")
    A("")
    A("Catálogos (`README.md` da pasta de skills), gerados (`INTERFACES.md`, `references/interface.md`) "
      "e `relatorios/` ficam fora da contagem de propósito: catálogo e gerado citam "
      "todo mundo e esconderiam a órfã; relatório é registro datado.")
    A("")

    # O custo que importa não é o tamanho da base: é o que ela cobra por sessão.
    desc_bytes = corpo_bytes = 0
    for i in ids:
        sk = PROPRIAS / i / "SKILL.md"
        if not sk.exists():
            continue
        corpo_bytes += sk.stat().st_size
        t = sk.read_text(encoding="utf-8", errors="replace")
        fim = t.find("\n---", 4)
        desc_bytes += len(t[:fim if fim > 0 else 0].encode("utf-8"))
    A("## Custo medido")
    A("")
    A("| O que | Quando carrega | Tamanho |")
    A("| --- | --- | ---: |")
    A(f"| frontmatter (`name` + `description`) das {len(ids)} próprias | **toda sessão**, sempre | "
      f"{desc_bytes // 1024}KB ~{round(desc_bytes / 4000)}k tokens |")
    A(f"| corpo das {len(ids)} próprias | só a que dispara — uma por vez | "
      f"{corpo_bytes // 1024}KB ~{round(corpo_bytes / 4000)}k tokens |")
    A("")
    A("O número de cima é o **custo fixo**, e é o que sobe a cada skill nova — a razão "
      "pela qual sub-skill foi decidida contra e `references/` foi decidida a favor "
      "(`roles/02-criacao-de-skills.md`). O de baixo nunca é pago inteiro.")
    A("")
    A(f"## Skills próprias · {len(ids)}")
    A("")
    A("| id | peso | refs | nº | quem cita esta skill |")
    A("| --- | --- | ---: | ---: | --- |")
    for i in ids:
        sk = PROPRIAS / i / "SKILL.md"
        if not sk.exists():
            A(f"| **{i}** | — | — | — | sem SKILL.md |")
            continue
        refs = PROPRIAS / i / "references"
        n_refs = len(list(refs.glob("*.md"))) if refs.is_dir() else 0
        ancora = "⚓ " if sk.stat().st_size > 20 * 1024 else ""
        quem = sorted({rotulo(f) for f in entra[i]})
        amostra = " · ".join(f"`{q}`" for q in quem[:4])
        if len(quem) > 4:
            amostra += f" _(+{len(quem) - 4})_"
        prova = "🧪 " if est.get(i, ("", "", ""))[0] == "prova" else ""
        A(f"| {prova}**{i}** | {ancora}{peso(sk)} | {n_refs or '—'} | **{len(quem)}** | "
          f"{amostra or '—'} |")
    A("")

    orfas = [i for i in ids if not entra[i]]
    portas = [i for i in ids if len(entra[i]) == 1]
    if orfas:
        A("### ⚠ Órfãs — nenhum arquivo leva a elas")
        A("")
        for i in orfas:
            A(f"- `{i}` — ou é porta de entrada nova, ou candidata a aposentar "
              "(`roles/05-loop-de-aprendizado.md`)")
        A("")
    if portas:
        A(f"**Citadas uma vez só:** {' · '.join(f'`{i}`' for i in portas)} — "
          "esperado em roteador e comando; suspeito numa skill de domínio.")
        A("")

    em_prova = [(i, v) for i, v in sorted(est.items()) if v[0] == "prova"]
    if em_prova:
        A(f"### 🧪 Em prova · {len(em_prova)}")
        A("")
        A("Nascidas por cobertura de tema, sem operação que as exija hoje. "
          "Não significa ruim — significa **não confirmada pelo uso**. Na data de revisão: "
          "usada ao menos uma vez em trabalho real → firma; não usada → decidir aposentar.")
        A("")
        A("| id | revisar em | por que está em prova |")
        A("| --- | --- | --- |")
        for i, (_, quando, evid) in em_prova:
            A(f"| `{i}` | {quando} | {evid} |")
        A("")
        A("O critério e a lista completa (inclusive as firmes, com a evidência de cada uma) "
          "estão em [`_estado.tsv`](_estado.tsv). O `doctor.sh` cobra a data quando vence.")
        A("")

    ext = EXTERNAS
    dirs_ext = sorted(p for p in ext.iterdir() if p.is_dir() and not p.name.startswith("_")) if ext.is_dir() else []
    A(f"## Skills externas · {len(dirs_ext)}")
    A("")
    A("| id | peso | ficha de origem |")
    A("| --- | --- | --- |")
    fichas = {p.name[: -len("-ORIGEM.md")] for p in ext.glob("*-ORIGEM.md")}
    for p in dirs_ext:
        sk = p / "SKILL.md"
        origem = next((f for f in sorted(fichas) if f.replace("-", "") in p.name.replace("-", "")), "")
        A(f"| `{p.name}` | {peso(sk) if sk.exists() else '—'} | "
          f"{'`' + origem + '-ORIGEM.md`' if origem else '— (ver README)'} |")
    A("")

    A("## Contexto, regras e comandos")
    A("")
    A("| arquivo | peso | o que é |")
    A("| --- | --- | --- |")
    natureza = {
        CFG.rel("fonte_roles"): "regra — vence a skill",
        CFG.rel("fonte_comandos"): "gatilho",
        CFG.rel("fonte_agentes"): "agente",
    }
    for pasta, o_que in natureza.items():
        d = RAIZ / pasta
        if not d.is_dir():
            continue
        for p in sorted(d.rglob("*.md")):
            if p.name == "README.md" or "_propostas" in p.parts:
                continue   # proposta é artefato de fluxo, não contexto de leitura
            A(f"| `{p.relative_to(RAIZ)}` | {peso(p)} | {o_que} |")
    A("")
    A("---")
    A("")
    A("*Regenere com `python3 <scripts>/catalogo.py --gerar` sempre que criar, "
      "remover ou renomear skill. O `doctor.sh` avisa quando este arquivo está atrasado.*")

    destino = CFG.p("catalogo_gerado")
    destino.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"  ✓ {destino.relative_to(RAIZ)} — {len(ids)} próprias, {len(dirs_ext)} externas, "
          f"{len(orfas)} órfã(s)")
    return 0


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else ""
    if modo in ("--validar", "--gerar"):
        guarda = subprocess.run(["bash", str(Path(__file__).resolve().parent / "conferir-sync.sh")])
        if guarda.returncode:
            print("  ! catálogo não verificado: guarda de sincronização inconclusiva", file=sys.stderr)
            sys.exit(2)
    if modo == "--validar":
        sys.exit(1 if validar() else 0)
    if modo == "--gerar":
        sys.exit(gerar())
    sys.exit(__doc__)
