#!/usr/bin/env bash
# Confere a saúde da pasta da camada de IA: frontmatter das skills, agentes, caminhos citados,
# divergência entre a fonte e os runtimes, e segredo esquecido no projeto.
#
# O inventário (peso, grafo de citação, órfãs) e a checagem de caminho vivem em
# catalogo.py — este script chama a validação e avisa quando o catálogo atrasou.
# Todos os caminhos vêm de harness.config.json (ver harness_config.py).
#
# Uso:  bash <scripts>/doctor.sh [--segredos | --segredos-tudo]
#
# --segredos       varredura RÁPIDA e ESCOPADA (~1s): raiz (profundidade 1) + a pasta da camada de
#                  IA (profundidade 3). Pega os suspeitos conhecidos. NÃO prova ausência.
# --segredos-tudo  varredura COMPLETA, em duas passadas: índice do Spotlight para
#                  padrão visível (volume inteiro, alcança até o que o find não atravessa)
#                  + find para dotfile, área por área, com teto de tempo.
#                  Relata explicitamente a área que não conseguiu cobrir — não existe
#                  "tudo limpo" cego. Pode levar minutos em projeto grande.
#                  Pastas extras para varrer: HARNESS_VARRER_EXTRA (caminhos separados por ':').

set -uo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
eval "$(python3 "$AQUI/harness_config.py" --sh)" || { echo "  ! config do harness ilegível"; exit 1; }
ROOT="$HC_RAIZ"
PAI="$(cd "$ROOT/.." 2>/dev/null && pwd)"
# ARRAY, não string: caminho pode ter espaço. Em string + `find $RAIZES` sem aspas o shell parte
# no espaço, o find não acha nada, o 2>/dev/null engole o erro e a varredura completa devolve
# "nenhum segredo" — um falso "tudo limpo" num gate de segurança.
RAIZES=("$ROOT")
if [ -n "${HARNESS_VARRER_EXTRA:-}" ]; then
  IFS=':' read -r -a _extras <<< "$HARNESS_VARRER_EXTRA"
  for _e in "${_extras[@]}"; do [ -d "$_e" ] && RAIZES+=("$_e"); done
fi

SRC_SKILLS="$ROOT/$HC_SKILLS"
SRC_PROPRIAS="$ROOT/$HC_FONTE_SKILLS"
SRC_EXTERNAS="$ROOT/$HC_FONTE_EXTERNAS"
SRC_AGENTS="$ROOT/$HC_FONTE_AGENTES"
SRC_COMANDOS="$ROOT/$HC_FONTE_COMANDOS"
SRC_ROLES="$ROOT/$HC_FONTE_ROLES"
PREFIXO_PROPRIAS="$HC_PREFIXO_PROPRIAS"   # prefixo obrigatório das skills próprias; vazio desliga a regra
TETO_DESC="$HC_TETO_DESCRIPTION"
TARGETS=("${HC_RUNTIMES_SKILLS[@]}")

SEGREDOS=0
[ "${1:-}" = "--segredos" ] && SEGREDOS=1
[ "${1:-}" = "--segredos-tudo" ] && SEGREDOS=2

problemas=0
alerta() { printf '  ! %s\n' "$*"; problemas=$((problemas+1)); }
ok()     { printf '  ✓ %s\n' "$*"; }

campo() { # campo <arquivo> <chave> -> valor do frontmatter (aceita >- , | e continuação)
  awk -v k="$2" '
    NR==1 && $0!="---" {exit}
    NR>1 && $0=="---" {exit}
    !cap && index($0, k": ")==1 {
      v=$0; sub("^"k": ","",v)
      if (v==">-" || v==">" || v=="|" || v=="|-") { cap=1; next }
      buf=v; cap=1; next
    }
    !cap && $0==k":" { cap=1; next }
    cap {
      if ($0 ~ /^[A-Za-z0-9_-]+:/) exit
      line=$0; sub(/^[ \t]+/,"",line)
      if (line=="") next
      buf = (buf=="" ? line : buf" "line)
    }
    END {
      # tira aspas envolventes: frontmatter de terceiro costuma usar name: "x"
      gsub(/^[ \t]+|[ \t]+$/, "", buf)
      if (buf ~ /^".*"$/ || buf ~ /^\x27.*\x27$/) buf = substr(buf, 2, length(buf)-2)
      print buf
    }
  ' "$1"
}

echo "=== 0. Disco × nuvem ==="
# Verificador que roda sobre estado falso devolve "tudo certo" para o que está quebrado.
# Guarda opcional: desligada por padrão (sincronizacao.ativa=false), então só imprime a nota.
if ! bash "$AQUI/conferir-sync.sh"; then
  alerta "o disco não reflete a nuvem — tudo abaixo pode estar medindo estado velho"
fi

echo ""
echo "=== 1. Estrutura ==="
for d in "$HC_SKILLS" "$HC_FONTE_AGENTES" "$HC_FONTE_ROLES" "$HC_FONTE_COMANDOS" "$HC_FONTE_LOOPS" "$HC_SCRIPTS"; do
  [[ -d "$ROOT/$d" ]] && ok "$d" || alerta "$d — faltando"
done
for f in "$HC_SKILLS/README.md" "$HC_FONTE_AGENTES/README.md" "$HC_FONTE_ROLES/README.md" \
         "$HC_FONTE_COMANDOS/README.md" "$HC_FONTE_LOOPS/README.md"; do
  [[ -f "$ROOT/$f" ]] || alerta "$f — faltando"
done

echo ""
echo "=== 2. Skills ==="
# <skills>/<grupo>/<skill>: as skills próprias e as externas. `tools/` (registro citado por skills) não é skill.
lista_skills() {
  for base in "$SRC_PROPRIAS" "$SRC_EXTERNAS"; do
    [[ -d "$base" ]] && find "$base" -mindepth 1 -maxdepth 1 -type d -not -name '_*' -not -name '.*' -not -path "$SRC_SKILLS/tools/*"
  done | sort
}
total=0
while IFS= read -r s; do
  name="$(basename "$s")"
  total=$((total+1))
  if [[ ! -f "$s/SKILL.md" ]]; then alerta "$name — sem SKILL.md"; continue; fi
  fm_arquivo="$s/SKILL.md"
  if [[ "$s" == "$SRC_EXTERNAS/"* && -f "$ROOT/${TARGETS[0]}/$name/SKILL.md" ]]; then
    fm_arquivo="$ROOT/${TARGETS[0]}/$name/SKILL.md"   # externa: o runtime pode ter a versão adaptada
  fi
  fm_name="$(campo "$fm_arquivo" name)"
  fm_desc="$(campo "$fm_arquivo" description)"
  [[ -z "$fm_name" ]] && alerta "$name — frontmatter sem 'name'"
  [[ -z "$fm_desc" ]] && alerta "$name — frontmatter sem 'description'"
  [[ -n "$fm_name" && "$fm_name" != "$name" ]] && \
    alerta "$name — 'name: $fm_name' diverge do nome da pasta"
  # ${#var} conta BYTES quando o locale não é UTF-8 (caso do launchd): "ção" vira 5. A regra é em caracteres.
  n_desc=$(printf '%s' "$fm_desc" | LC_ALL=en_US.UTF-8 wc -m | tr -d ' ')
  # Skill com disable-model-invocation: true só roda quando a pessoa chama (/nome): a description não dispara nada,
  # então descrição curta não é defeito.
  [[ -n "$fm_desc" && $n_desc -lt 60 && "$(campo "$fm_arquivo" disable-model-invocation)" != "true" ]] && \
    alerta "$name — description curta demais ($n_desc car.); pode nunca disparar"
  # Sensores baratos de qualidade: o que se aprendeu a olhar à mão vira checagem.
  [[ -n "$fm_desc" && $n_desc -gt 1024 ]] && \
    alerta "$name — description com $n_desc car.: acima do limite de 1024 da spec Agent Skills"
  if [[ "$s" == "$SRC_PROPRIAS/"* ]]; then
    # prefixo das próprias (vazio = sem regra); externa mantém o nome original
    [[ -z "$PREFIXO_PROPRIAS" || "$name" == "$PREFIXO_PROPRIAS"* ]] || \
      alerta "$name — fora da convenção de nome (prefixo '$PREFIXO_PROPRIAS')"
    [[ -n "$fm_desc" && $n_desc -gt $TETO_DESC ]] && \
      alerta "$name — description com $n_desc car.; teto do projeto é $TETO_DESC (pesa em toda sessão — encurte)"
    # "Conecta com" só é cobrado onde o projeto o declarou como convenção (roles/02);
    # o roteador é índice: cita todo mundo e ninguém precisa citá-lo de volta
    if grep -q "Conecta com" "$SRC_ROLES/02-criacao-de-skills.md" 2>/dev/null; then
      [[ "$name" == roteador-de-skills ]] || grep -q '^## Conecta com' "$s/SKILL.md" || \
        alerta "$name — sem bloco '## Conecta com' (skill nasce citada; roles/02)"
    fi
  fi
  if ! python3 - "$fm_arquivo" <<'PY' 2>/dev/null
import sys
try:
    import yaml
except ImportError:
    sys.exit(0)
linhas = open(sys.argv[1], encoding="utf-8", errors="replace").read().split("\n")
if not linhas or linhas[0].strip() != "---":
    sys.exit(1)
fim = next((i for i, l in enumerate(linhas[1:], 1) if l.strip() == "---"), None)
if fim is None:
    sys.exit(1)
try:
    d = yaml.safe_load("\n".join(linhas[1:fim]))
except Exception:
    sys.exit(1)
sys.exit(0 if isinstance(d, dict) and d.get("name") and d.get("description") else 1)
PY
  then
    alerta "$name — frontmatter não é YAML válido (ou sem name/description parseáveis); a skill pode não carregar"
  fi
  grep -q "$name" "$SRC_SKILLS/README.md" 2>/dev/null || \
    alerta "$name — fora do catálogo em $HC_SKILLS/README.md"
  if grep -rqlE '/Users/[A-Za-z0-9._-]+/' "$s" --include='*.md' --include='*.py' --include='*.sh' 2>/dev/null; then
    alerta "$name — caminho absoluto /Users/... hardcoded (quebra em outra máquina; use caminho relativo ou PROJETO_RAIZ)"
  fi
  [[ -f "$s/SKILL.md" && -z "$fm_name" ]] || ok "$name"
done < <(lista_skills)
echo "  total: $total"
for o in "$SRC_EXTERNAS"/*-ORIGEM.md; do
  [[ -f "$o" ]] || continue
  n="$(basename "$o" -ORIGEM.md)"
  grep -q "$n" "$SRC_SKILLS/README.md" 2>/dev/null || alerta "externa $n — ficha ORIGEM sem linha no catálogo"
done

echo ""
echo "=== 3. Agentes ==="
codex_nao_lido=0
while IFS= read -r a; do
  n="$(basename "$a" .md)"
  fm_name="$(campo "$a" name)"
  fm_desc="$(campo "$a" description)"
  fm_tools="$(campo "$a" tools)"
  [[ -z "$fm_name" ]] && alerta "$n — sem 'name'"
  [[ -z "$fm_desc" ]] && alerta "$n — sem 'description'"
  [[ -z "$fm_tools" ]] && alerta "$n — sem 'tools' declarado (menor privilégio)"
  grep -q "$n" "$SRC_AGENTS/README.md" 2>/dev/null || alerta "$n — fora do catálogo"
  # Espelho do Codex: gerado pelo install.sh e portanto comparável byte a byte. Mantido à mão,
  # ele deriva — dois runtimes, dois agentes com o mesmo nome e conteúdo diferente.
  esp="$ROOT/$HC_RUNTIME_AGENTES_TOML/$n.toml"
  if [[ ! -f "$esp" ]]; then
    alerta "$n — sem espelho $HC_RUNTIME_AGENTES_TOML/$n.toml (rode install.sh)"
  elif ! head -c 1 "$esp" >/dev/null 2>&1; then
    codex_nao_lido=$((codex_nao_lido + 1))   # a nuvem não baixou o .toml (dataless): não lido, não divergente
  elif ! diff -q <(python3 "$AQUI/agente-para-toml.py" "$a" 2>/dev/null) "$esp" >/dev/null 2>&1; then
    alerta "$n — espelho .codex divergente da fonte (rode install.sh)"
  fi
  ok "$n"
done < <(find "$SRC_AGENTS" -maxdepth 1 -name '*.md' -not -name 'README.md' | sort)
[[ $codex_nao_lido -gt 0 ]] && alerta "$codex_nao_lido espelho(s) $HC_RUNTIME_AGENTES_TOML sem leitura: arquivo da nuvem não baixado (dataless) — marque a pasta como disponível off-line"

# Arquivo que não é .md na raiz da pasta de agentes é invisível para as duas rotinas: o
# install.sh copia só *.md e este checador varre só *.md. Nem agente, nem arquivo.
while IFS= read -r x; do
  alerta "$(basename "$x") — não é .md na raiz de $HC_FONTE_AGENTES/: nenhuma rotina o enxerga. Vire agente .md ou mova para $HC_FONTE_AGENTES/_arquivo/"
done < <(find "$SRC_AGENTS" -maxdepth 1 -type f ! -name '*.md' ! -name '.DS_Store' | sort)

echo ""
echo "=== 3b. Comandos ==="
for c in "$SRC_COMANDOS"/*.md; do
  [[ -f "$c" ]] || continue
  b="$(basename "$c")"
  [[ "$b" == "README.md" ]] && continue
  head -1 "$c" | grep -q -- "---" || alerta "comandos/$b — sem frontmatter"
  grep -q "^allowed-tools:" "$c" || alerta "comandos/$b — sem 'allowed-tools' (menor privilégio)"
  grep -q "$b" "$SRC_COMANDOS/README.md" 2>/dev/null || alerta "comandos/$b — fora do catálogo"
  # Comando e skill com o mesmo nome: no Claude Code a skill vence e o comando nunca roda
  # (o portão de um loop pode ser pulado em silêncio por isso).
  cmd="$(basename "$c" .md)"
  for sk in "$SRC_PROPRIAS/$cmd" "$SRC_EXTERNAS/$cmd"; do
    [[ -f "$sk/SKILL.md" ]] && alerta "/$cmd — colide com a skill ${sk#"$ROOT"/}; a skill vence e o comando não roda (renomeie o comando)"
  done
  ok "/$cmd"
done

echo ""
echo "=== 3c. Caminhos citados e catálogo gerado ==="
# Skill que manda abrir caminho inexistente é seguida com confiança. O checador
# distingue a notação de documento (a partir da raiz) da de link relativo — ver catalogo.py.
if command -v python3 >/dev/null 2>&1; then
  rc=0
  saida="$(python3 "$AQUI/catalogo.py" --validar 2>&1)" || rc=$?
  printf '%s\n' "$saida"
  n="$(printf '%s\n' "$saida" | grep -c '^  !' || true)"
  problemas=$((problemas + n))
  if [[ $rc -ne 0 && $n -eq 0 ]]; then
    alerta "catalogo.py --validar não concluiu (código $rc); caminhos NÃO verificados"
  fi

  # bloco gerado não se edita à mão; só se regenera. Aviso quando atrasou.
  cat_gerado="$ROOT/$HC_CATALOGO_GERADO"
  if [[ ! -f "$cat_gerado" ]]; then
    alerta "$HC_CATALOGO_GERADO — não existe (rode catalogo.py --gerar)"
  else
    # .tsv entra porque o estado das skills é embutido no catálogo gerado
    novos="$(find "$SRC_SKILLS" \( -name '*.md' -o -name '*.tsv' \) -newer "$cat_gerado" -not -name 'CATALOGO-GERADO.md' 2>/dev/null | wc -l | tr -d ' ')"
    if [[ "$novos" -gt 0 ]]; then
      alerta "CATALOGO-GERADO.md atrasado — $novos arquivo(s) de skill mudaram depois dele (python3 $HC_SCRIPTS/catalogo.py --gerar)"
    else
      ok "catálogo gerado em dia"
    fi
  fi
else
  echo "  - python3 ausente: checagem de caminho e catálogo puladas"
fi

echo ""
echo "=== 4. Divergência fonte × runtimes ==="
nao_lidos=0  # comparações que falharam por arquivo ilegível (nuvem não baixou), não por diferença
if python3 "$AQUI/interfaces.py" --validar; then ok "contratos e referências de interface válidos"; else alerta "interfaces inválidas ou cobertura incompleta"; fi
for t in "${TARGETS[@]}"; do
  [[ -d "$ROOT/$t" ]] || { echo "  - $t não existe (rode install.sh)"; continue; }
  drift=0
  while IFS= read -r s; do
    name="$(basename "$s")"
    if [[ ! -d "$ROOT/$t/$name" ]]; then
      alerta "$t/$name — não instalada"; drift=1; continue
    fi
    rc=0; python3 "$AQUI/interfaces.py" --comparar "$s" "$ROOT/$t/$name" >/dev/null 2>&1 || rc=$?
    if [[ $rc -eq 3 ]]; then
      nao_lidos=$((nao_lidos + 1)); drift=1
    elif [[ $rc -ne 0 ]]; then
      alerta "$t/$name — conteúdo diferente da fonte (install.sh vai sobrescrever)"
      drift=1
    fi
  done < <(lista_skills)
  # O outro sentido: skill no runtime sem fonte. Conferir só fonte → runtime deixa skill fundida
  # ou aposentada, e cópias de conflito da nuvem ("nome 2"), ativas sem alerta.
  while IFS= read -r d; do
    name="$(basename "$d")"
    compgen -G "$SRC_SKILLS/*/$name/SKILL.md" >/dev/null && continue
    alerta "$t/$name — no runtime sem fonte (install.sh manda para a Lixeira)"; drift=1
  done < <(find "$ROOT/$t" -mindepth 1 -maxdepth 1 -type d | sort)
  [[ $drift -eq 0 ]] && ok "$t em dia"
done
if [[ $nao_lidos -gt 0 ]]; then
  alerta "$nao_lidos comparação(ões) sem leitura: arquivo da nuvem não baixado (dataless). Em execução agendada o macOS não baixa sob demanda — marque a pasta da camada de IA e as pastas dos runtimes como disponíveis off-line"
fi

echo ""
echo "=== 4b. Fonte de verdade ==="
# Quem é original e quem é cópia, declarado em FONTE-DE-VERDADE.json e conferido
# contra o disco. Sem isto, uma rotina de deduplicação decide por semelhança de
# conteúdo — e pode manter a réplica e descartar o original.
FV="$ROOT/$HC_FONTE_DE_VERDADE"
if [[ ! -f "$FV" ]]; then
  alerta "$HC_FONTE_DE_VERDADE — não existe; nenhuma rotina sabe qual cópia é a boa"
elif ! command -v python3 >/dev/null 2>&1; then
  echo "  - python3 ausente: checagem da fonte de verdade pulada"
else
  fv_saida="$(python3 - "$ROOT" "$FV" <<'PYFV'
import json, sys, os, unicodedata
raiz, arq = sys.argv[1], sys.argv[2]

# O APFS guarda nome acentuado em NFD ("u" + acento combinante); o JSON vem em NFC
# ("ú", um code point). os.path.isdir casa os dois (o lookup do macOS é insensível à
# normalização), mas `in` sobre string, não. Sem isto, toda área com acento aparece
# como não declarada — alertas falsos permanentes ensinam a ignorar a seção inteira.
def nfc(x):
    return unicodedata.normalize("NFC", x)
try:
    d = json.load(open(arq, encoding="utf-8"))
except Exception as e:
    print(f"  ! FONTE-DE-VERDADE.json ilegível: {e}"); sys.exit(0)
marcador = d.get("marcador_nos_gerados", "_GERADO-NAO-EDITAR.txt")
for c in d.get("canonico", []):
    p = os.path.join(raiz, c["caminho"])
    if not os.path.isdir(p):
        if not c.get("opcional"):
            print(f"  ! canônico não existe: {c['caminho']}")
        continue
    if not os.listdir(p) and not c.get("pode_ficar_vazio"):
        print(f"  ! canônico VAZIO: {c['caminho']} — assinatura de deduplicação que descartou o original")
    if os.path.exists(os.path.join(p, marcador)):
        print(f"  ! INVERSÃO: {c['caminho']} é canônico mas tem marcador de gerado")
for g in d.get("gerados", []):
    p = os.path.join(raiz, g["caminho"])
    if not os.path.isdir(p):
        print(f"  ! gerado não existe: {g['caminho']} (rode install.sh)"); continue
    if g.get("sem_marcador"):
        continue  # declarado sem marcador (pasta gerada que outra ferramenta governa)
    if not os.path.exists(os.path.join(p, marcador)):
        print(f"  ! gerado sem marcador: {g['caminho']}/{marcador} (rode install.sh)")
PYFV
)"
  if [[ -n "$fv_saida" ]]; then
    printf '%s\n' "$fv_saida"
    problemas=$((problemas + $(printf '%s\n' "$fv_saida" | grep -c '^  !' || true)))
  else
    n_can=$(python3 -c "import json;print(len(json.load(open('$FV',encoding='utf-8'))['canonico']))" 2>/dev/null || echo "?")
    n_ger=$(python3 -c "import json;print(len(json.load(open('$FV',encoding='utf-8'))['gerados']))" 2>/dev/null || echo "?")
    ok "$n_can canônico(s) íntegro(s), $n_ger gerado(s) marcado(s)"
  fi
fi

echo ""
echo "=== 4c. Áreas do projeto ==="
# As áreas vêm do arquivo `areas` do config (padrão ia/AREAS.json) e são conferidas contra o disco,
# nos dois sentidos: declarada que sumiu e pasta na raiz que ninguém declarou. Declaração que só
# existe em código não é conferível por quem lê o projeto. Opcional: sem o arquivo, a seção só avisa.
AR="$ROOT/$HC_AREAS"
if [[ ! -f "$AR" ]]; then
  echo "  - $HC_AREAS ausente: declare as áreas da raiz para conferi-las (opcional)"
elif ! command -v python3 >/dev/null 2>&1; then
  echo "  - python3 ausente: checagem das áreas pulada"
else
  ar_saida="$(python3 - "$ROOT" "$AR" "$ROOT/$HC_FONTE_DE_VERDADE" "$HC_INDICE" <<'PYAR'
import json, sys, os, unicodedata
raiz, arq, arq_fv, indice = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]

# O APFS guarda nome acentuado em NFD ("u" + acento combinante); o JSON vem em NFC
# ("ú", um code point). os.path.isdir casa os dois (o lookup do macOS é insensível à
# normalização), mas `in` sobre string, não. Resolver pela listagem funciona nos dois.
def nfc(x):
    return unicodedata.normalize("NFC", x)
try:
    d = json.load(open(arq, encoding="utf-8"))
except Exception as e:
    print(f"  ! AREAS.json ilegível: {e}"); sys.exit(0)

declaradas = {nfc(a["nome"]) for a in d.get("areas", [])}
reais = {nfc(n): n for n in os.listdir(raiz)}
for nome in sorted(declaradas):
    real = reais.get(nome)
    if real is None or not os.path.isdir(os.path.join(raiz, real)):
        print(f"  ! área declarada não existe no disco: {nome}/")

# O outro sentido: o que está na raiz e ninguém declarou. Gerados vêm do outro arquivo.
try:
    fv = json.load(open(arq_fv, encoding="utf-8"))
    gerados = {nfc(g["caminho"].split("/")[0]) for g in fv.get("gerados", [])}
except Exception:
    gerados = set()

# Arquivos admitidos na raiz: o índice, os de instrução de IA que os runtimes só leem na raiz e o
# que AREAS.json declarar em `arquivos_na_raiz`.
permitidos = {indice, "CLAUDE.md", "AGENTS.md"} | set(d.get("arquivos_na_raiz", []))
for nome in sorted(os.listdir(raiz)):
    if nome.startswith(".") or nfc(nome) in declaradas or nfc(nome) in gerados:
        continue
    cheio = os.path.join(raiz, nome)
    if os.path.isdir(cheio):
        print(f"  ! pasta na raiz sem declaração: {nome}/ — declare em AREAS.json ou tire da raiz")
    elif nome not in permitidos:
        print(f"  ! arquivo solto na raiz: {nome} — a regra da raiz não admite")
PYAR
)"
  if [[ -n "$ar_saida" ]]; then
    printf '%s\n' "$ar_saida"
    problemas=$((problemas + $(printf '%s\n' "$ar_saida" | grep -c '^  !' || true)))
  else
    n_ar=$(python3 -c "import json,sys;print(len(json.load(open(sys.argv[1],encoding='utf-8'))['areas']))" "$AR" 2>/dev/null || echo "?")
    ok "$n_ar área(s) declarada(s) e conferida(s); raiz limpa"
  fi
fi

echo "=== 4d. Loops ==="
# Loop registrado que não roda, que falha em círculo ou que se dá um estágio que a regra
# proíbe só aparece aqui. O diário pesa mais que o arquivo em disco: registro bonito sem
# rodada recente é achado, não sucesso. Regra em roles/07-engenharia-de-loop.md.
if command -v python3 >/dev/null 2>&1 && [[ -f "$AQUI/loops.py" ]]; then
  saida="$(python3 "$AQUI/loops.py" --validar 2>&1)"
  printf '%s\n' "$saida"
  n="$(printf '%s\n' "$saida" | grep -c '^  !' || true)"
  problemas=$((problemas + n))
else
  echo "  - loops.py ou python3 ausente: checagem dos loops pulada"
fi

echo ""
echo "=== 4d2. Patches propostos ==="
# Fila de patches de skill/regra (<propostas>/patches/). Proposta que não casa mais
# com o alvo é problema: o arquivo mudou e ela precisa ser refeita. Pendente velha é só aviso.
# Regra em roles/05-loop-de-aprendizado.md, seção "Patch: a proposta que se aplica".
if command -v python3 >/dev/null 2>&1 && [[ -f "$AQUI/propostas.py" ]]; then
  saida="$(PYTHONDONTWRITEBYTECODE=1 python3 "$AQUI/propostas.py" --validar 2>&1)"
  printf '%s\n' "$saida"
  n="$(printf '%s\n' "$saida" | grep -c '^  !' || true)"
  problemas=$((problemas + n))
else
  echo "  - propostas.py ou python3 ausente: checagem da fila pulada"
fi

echo ""
echo "=== 4e. Hooks ==="
# Hook roda no Claude Code, não no modelo, e quebrado falha calado. Aqui: órfão, script frio
# na nuvem (a ferramenta espera o timeout em todo disparo), sintaxe, aspas, evento ou matcher
# que nunca casa, duplicado entre camadas, guard sem registro e o custo do caminho quente.
# Só a camada do projeto conta problema; usuário e plugin saem como aviso (~).
if command -v python3 >/dev/null 2>&1 && [[ -f "$AQUI/hooks.py" ]]; then
  saida="$(python3 "$AQUI/hooks.py" --validar 2>&1)"
  printf '%s\n' "$saida"
  n="$(printf '%s\n' "$saida" | grep -c '^  !' || true)"
  problemas=$((problemas + n))
else
  echo "  - hooks.py ou python3 ausente: checagem dos hooks pulada"
fi

echo ""
echo "=== 7. Cofre de segredos ($HC_COFRE_DIR) ==="
# Segredo só entra no projeto cifrado, pelo cofre.py. Aqui se confere: todas as entradas íntegras (assinatura
# HMAC) e decifráveis com a chave desta máquina; nenhum arquivo em claro solto na pasta; hook do agente ativo.
if [[ -f "$AQUI/cofre.py" ]] && command -v python3 >/dev/null 2>&1; then
  cf_saida="$(PYTHONDONTWRITEBYTECODE=1 python3 "$AQUI/cofre.py" verificar 2>&1)"
  printf '%s\n' "$cf_saida"
  problemas=$((problemas + $(printf '%s\n' "$cf_saida" | grep -c '^  !' || true)))
  grep -q "guard-cofre.sh" "$ROOT/.claude/settings.json" 2>/dev/null \
    && ok "hook guard-cofre.sh registrado (o agente usa run, não get)" \
    || alerta ".claude/settings.json sem o hook guard-cofre.sh — o agente poderia imprimir segredo"
else
  echo "  - cofre.py ou python3 ausente: checagem pulada"
fi
echo ""
echo "=== 8. Padrão de UTM (skill padrao-de-utm) ==="
# Todo par origem+mídia que o projeto usa (combinacoes.json da skill) precisa existir na biblioteca de UTM
# e cair no canal do GA4 declarado; a cópia da biblioteca na skill precisa bater com a fonte; e o
# registro de campanhas só aceita URL no padrão. Divergência aqui é relatório errado em silêncio.
# Só roda se a skill padrao-de-utm existir no projeto.
if [[ -f "$AQUI/utm.py" && -d "$SRC_PROPRIAS/padrao-de-utm" ]] && command -v python3 >/dev/null 2>&1; then
  utm_saida="$(PYTHONDONTWRITEBYTECODE=1 python3 "$AQUI/utm.py" verificar 2>&1)"
  printf '%s\n' "$utm_saida"
  problemas=$((problemas + $(printf '%s\n' "$utm_saida" | grep -c '^  !' || true)))
else
  echo "  - skill padrao-de-utm ausente (ou utm.py/python3): checagem pulada"
fi
echo ""
echo "=== 5. Segredos no projeto ==="
if [ $SEGREDOS -eq 0 ]; then
  echo "  - pulado. --segredos = rápido e escopado (~1s) · --segredos-tudo = projeto inteiro (minutos)"
elif [ $SEGREDOS -eq 2 ]; then
  # ---------------------------------------------------------------------------
  # Varredura COMPLETA, em duas passadas — e nunca um "tudo limpo" cego.
  #
  # Em pasta sincronizada por nuvem, árvores não materializadas fazem o find ficar parado em I/O
  # (cada listagem é ida e volta de rede, e o -prune não resolve). Por isso:
  #   passada 1  Spotlight (mdfind) para os padrões VISÍVEIS — cobre o volume
  #              inteiro em ~1s, inclusive as duas pastas que o find não atravessa
  #   passada 2  find para os padrões OCULTOS (Spotlight não indexa dotfile),
  #              área por área, com TETO DE TEMPO e relato de quem estourou
  # ---------------------------------------------------------------------------
  TETO=60
  achou=0
  quebrou=0

  for raiz in "${RAIZES[@]}"; do
    if [ ! -d "$raiz" ]; then
      alerta "raiz não encontrada: $raiz"; quebrou=1; continue
    fi
    # Autoteste: raiz que existe tem entrada. Sem isso, vazio não é prova.
    # (não usar -name com acento: o disco guarda em NFD e a string vem em NFC)
    if [ -z "$(find "$raiz" -mindepth 1 -maxdepth 1 -print 2>/dev/null | head -1)" ]; then
      alerta "autoteste falhou em $raiz — o find não devolveu nem uma entrada; vazio aqui não é prova"
      quebrou=1; continue
    fi

    nome_raiz="$(basename "$raiz")"

    # ---- passada 1: Spotlight, padrões visíveis, volume inteiro
    # `mdfind -name` casa PEDAÇO do nome, então cada termo vem com o glob real ao
    # lado: sem isso, `bigquery-` acusaria um artigo `bigquery-plataforma...md`
    # e `recovery_code` um schema `.yaml`.
    if command -v mdfind >/dev/null 2>&1; then
      for par in "recovery-code|*recovery-code*" "recovery_code|*recovery_code*" \
                 "bigquery-|bigquery-*.json" "service-account|*service-account*.json" \
                 "service_account|*service_account*.json" "credentials.json|credentials.json" \
                 ".pem|*.pem" "id_rsa|id_rsa*" "id_ed25519|id_ed25519*" \
                 ".p12|*.p12" ".pfx|*.pfx" ".htpasswd|.htpasswd"; do
        termo="${par%%|*}"; glob="${par#*|}"
        while IFS= read -r f; do
          [ -z "$f" ] && continue
          base="$(basename "$f")"
          # shellcheck disable=SC2254
          case "$base" in $glob) ;; *) continue ;; esac
          case "$base" in *.example|*.sample|*.template) continue ;; esac
          # varredura por NOME: schema, código e texto que só citam o termo não são segredo
          case "$base" in *.yaml|*.yml|*.md|*.ts|*.tsx|*.js|*.jsx|*.py|*.go|*.rb|*.php|*.html|*.sql|*.csv) continue ;; esac
          alerta "segredo (índice): ${f#$PAI/}"
          achou=1
        done < <(mdfind -onlyin "$raiz" -name "$termo" 2>/dev/null)
      done
      echo "  · $nome_raiz — padrões visíveis: volume inteiro pelo índice do Spotlight"
    else
      alerta "mdfind ausente: a passada de índice não rodou e as pastas que o find não atravessa ficaram sem cobertura"
      quebrou=1
    fi

    # ---- passada 2: find por área, para dotfile, com teto de tempo
    while IFS= read -r area; do
      [ -z "$area" ] && continue
      nome_area="${area#$raiz/}"
      t0=$(date +%s)
      saida_area="$(perl -e 'alarm shift; exec @ARGV' "$TETO" \
        find "$area" \
          \( -name node_modules -o -name .git -o -name vendor -o -name '.venv' -o -name '_backups' \) -prune -o \
          -type f \( -name '.env' -o -name '.env.*' -o -name '.npmrc' -o -name '.netrc' -o -name '.htpasswd' \) \
          ! -name '*.example' ! -name '*.sample' ! -name '*.template' -print 2>/dev/null)"
      gasto=$(( $(date +%s) - t0 ))
      if [ "$gasto" -ge "$TETO" ]; then
        # Não desista da área inteira: desça um nível. Em geral só poucas subpastas travam.
        sub_ok=0; sub_fora=""
        while IFS= read -r sub; do
          [ -z "$sub" ] && continue
          t1=$(date +%s)
          saida_sub="$(perl -e 'alarm shift; exec @ARGV' "$TETO" \
            find "$sub" \
              \( -name node_modules -o -name .git -o -name vendor -o -name '.venv' -o -name '_backups' \) -prune -o \
              -type f \( -name '.env' -o -name '.env.*' -o -name '.npmrc' -o -name '.netrc' -o -name '.htpasswd' \) \
              ! -name '*.example' ! -name '*.sample' ! -name '*.template' -print 2>/dev/null)"
          if [ $(( $(date +%s) - t1 )) -ge "$TETO" ]; then
            sub_fora="$sub_fora $(basename "$sub")"
            continue
          fi
          sub_ok=$((sub_ok+1))
          while IFS= read -r f; do
            [ -z "$f" ] && continue
            alerta "segredo em caminho sincronizado: ${f#$PAI/}"
            achou=1
          done < <(printf '%s\n' "$saida_sub")
        done < <(find "$area" -mindepth 1 -maxdepth 1 -type d ! -name '.*' -print 2>/dev/null | sort)
        if [ -n "$sub_fora" ]; then
          alerta "NÃO COBERTO (estourou ${TETO}s):$(printf '%s' "$sub_fora" | sed "s| | $nome_area/|g") — a nuvem não entrega estas árvores nesta máquina ($sub_ok subpasta(s) cobertas)"
          quebrou=1
        else
          echo "  · $nome_raiz/$nome_area — coberta por subdivisão ($sub_ok subpastas)"
        fi
        continue
      fi
      while IFS= read -r f; do
        [ -z "$f" ] && continue
        alerta "segredo em caminho sincronizado: ${f#$PAI/}"
        achou=1
      done < <(printf '%s\n' "$saida_area")
    done < <(find "$raiz" -mindepth 1 -maxdepth 1 -type d ! -name '.*' -print 2>/dev/null | sort)
  done

  echo ""
  if [ $quebrou -eq 1 ]; then
    echo "  ⚠ a varredura NÃO cobriu tudo. Os padrões visíveis (chave, service account,"
    echo "    recovery code, .pem, .p12) estão cobertos pelo índice; o que"
    echo "    ficou de fora é DOTFILE dentro das árvores marcadas NÃO COBERTO acima."
    echo "    Não trate o item como fechado — registre o que foi coberto, com a data."
  elif [ $achou -eq 0 ]; then
    ok "nenhum segredo nas raízes varridas, visível ou oculto — este é o resultado que fecha o item"
  else
    echo "  → ver $HC_FONTE_ROLES/01-guardrails.md: mover para gerenciador de senhas e ROTACIONAR"
  fi

else
# Varredura escopada: projeto grande pode ter centenas de milhares de arquivos; varrer tudo levaria minutos.
achou=0
verifica() { # verifica <subcaminho relativo> <profundidade>
  [ -d "$ROOT/$1" ] || [ -f "$ROOT/$1" ] || return 0
  find "$ROOT/$1" -maxdepth "$2" \
    \( -name node_modules -o -name .git -o -name vendor \) -prune -o \
    -type f \( -name '.env' -o -name '.env.*' -o -name '*recovery-codes*' \
       -o -name '*service-account*.json' \) ! -name '*.example' ! -name '*.sample' -print 2>/dev/null
}
for alvo in "." "$HC_AI_DIR"; do
  prof=3; [ "$alvo" = "." ] && prof=1
  while IFS= read -r f; do
    [ -z "$f" ] && continue
    alerta "segredo em caminho sincronizado: ${f#$ROOT/}"
    achou=1
  done < <(verifica "$alvo" "$prof")
done
[ $achou -eq 0 ] && ok "nenhum padrão conhecido nos caminhos verificados"
[ $achou -eq 1 ] && echo "  → ver $HC_FONTE_ROLES/01-guardrails.md: mover para gerenciador de senhas e ROTACIONAR"
echo "  ⚠ escopo desta varredura: raiz (prof. 1) e $HC_AI_DIR (prof. 3). NÃO cobre o resto do projeto,"
echo "    nem nada mais fundo que 3 níveis. Ausência aqui não é prova."
echo "  → --segredos-tudo cobre muito mais: padrão visível no volume inteiro (índice do"
echo "    Spotlight) + dotfile área por área. Ele diz explicitamente o que não conseguiu cobrir."

fi

echo ""
if [[ $problemas -eq 0 ]]; then
  echo "Tudo certo."
else
  echo "$problemas ponto(s) de atenção."
  exit 1
fi
