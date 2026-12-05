#!/usr/bin/env bash
# Instala as skills e agentes da camada de IA nos diretórios que cada runtime lê.
#
#   <fonte_skills> + <fonte_externas>  ->  runtimes.skills   (padrão: .claude/skills .agents/skills .antigravity/skills)
#   <fonte_agentes>/*.md               ->  runtimes.agentes_md   (Markdown, como veio)
#                                      ->  runtimes.agentes_toml (o Codex lê TOML — convertido, não copiado)
#   <fonte_comandos>/*.md              ->  runtimes.comandos
#
# Fonte de verdade é a pasta da camada de IA (harness.config.json). Os alvos são gerados — não edite lá.
# Uso:  bash <scripts>/install.sh [--dry-run] [--rehidratar]
# Compatível com o bash 3.2 que vem no macOS.

set -eu

AQUI="$(cd "$(dirname "$0")" && pwd)"
eval "$(python3 "$AQUI/harness_config.py" --sh)"
ROOT="$HC_RAIZ"
SRC_PROPRIAS="$ROOT/$HC_FONTE_SKILLS"
SRC_EXTERNAS="$ROOT/$HC_FONTE_EXTERNAS"
SRC_SKILLS="$ROOT/$HC_SKILLS"
SRC_AGENTS="$ROOT/$HC_FONTE_AGENTES"
SRC_COMANDOS="$ROOT/$HC_FONTE_COMANDOS"
TARGETS="${HC_RUNTIMES_SKILLS[*]}"
RT_AG_MD="$HC_RUNTIME_AGENTES_MD"
RT_AG_TOML="$HC_RUNTIME_AGENTES_TOML"
RT_CMD="$HC_RUNTIME_COMANDOS"

DRY=0
REHIDRATAR=0
RSYNC_ARGS=(-a --delete)
for opcao in "$@"; do
  case "$opcao" in
    --dry-run) DRY=1 ;;
    --rehidratar) REHIDRATAR=1 ;;
    *) printf 'Opção desconhecida: %s\n' "$opcao" >&2; exit 2 ;;
  esac
done

say() { printf '%s\n' "$*"; }
run() { if [ "$DRY" -eq 1 ]; then say "  [dry-run] $*"; else "$@"; fi; }

# Marca o diretório como GERADO. Uma rotina que compare cópias e ache este arquivo
# sabe qual lado descartar — sem ele, uma deduplicação pode manter a réplica e apagar o original.
# Fica na RAIZ do alvo, não dentro de cada skill: o rsync --delete abaixo é por pasta
# de skill e apagaria um marcador colocado lá dentro.
marcar_gerado() {
  alvo="$1"; origem="$2"
  [ "$DRY" -eq 1 ] && { say "  [dry-run] marcador _GERADO-NAO-EDITAR.txt em $alvo"; return; }
  cat > "$ROOT/$alvo/_GERADO-NAO-EDITAR.txt" <<MARCADOR
Este diretório é GERADO. Não edite nada aqui — a edição some na próxima execução.

  origem  : $origem
  gerador : $HC_SCRIPTS/install.sh
  gerado  : $(date +%Y-%m-%d\ %H:%M)

Em deduplicação, conflito ou merge: ESTE LADO É O DESCARTÁVEL.
O original está em $origem. A declaração completa, legível por script, está em
$HC_FONTE_DE_VERDADE.

Uma rotina de deduplicação que decide por semelhança de conteúdo pode manter uma cópia
como esta e apagar o original; este marcador existe para impedir isso.
MARCADOR
}

# <skills>/tools/ (se existir) é um registro citado por skills por caminho relativo — não é skill,
# não se instala. Excluído aqui e no doctor.sh para não virar avisos de "sem SKILL.md" a cada execução.
lista_skills() {
  for base in "$SRC_PROPRIAS" "$SRC_EXTERNAS"; do
    [ -d "$base" ] && find "$base" -mindepth 1 -maxdepth 1 -type d ! -name '_*' ! -name '.*' ! -path "$SRC_SKILLS/tools/*"
  done | sort
}

say "Raiz: $ROOT"
[ "$DRY" -eq 1 ] && say "Modo simulação — nada será escrito."
say ""

# Guarda opcional (desligada por padrão): em pasta sincronizada por nuvem o disco pode mostrar pastas
# vazias enquanto a nuvem já tem tudo — o --delete abaixo congelaria o erro. Ver conferir-sync.sh.
say "→ disco × nuvem"
if [ "${SEM_GUARDA:-0}" = "1" ]; then
  say "  - guarda pulada (SEM_GUARDA=1: chamada por hook de ressincronização, que já correu a guarda na sessão)"
elif ! bash "$AQUI/conferir-sync.sh"; then
  say "  ! abortado: o disco não reflete a nuvem. Espere a fila de sincronização e rode de novo."
  exit 2
fi
say ""

say "→ contratos entre skills"
run python3 "$AQUI/interfaces.py" --validar --gerar
say ""

total=$(lista_skills | wc -l | tr -d ' ')
say "Skills encontradas: $total"

# Identificar stubs por metadados, sem tentar ler seus bytes.
REPLICAS_DATALESS=""
if [ "$REHIDRATAR" -eq 1 ]; then
  REPLICAS_DATALESS="$(python3 - "$ROOT" $TARGETS <<'PYDATALESS'
from pathlib import Path
import stat,sys
root=Path(sys.argv[1]);flag=getattr(stat,'SF_DATALESS',0x40000000)
for runtime in sys.argv[2:]:
    base=root/runtime
    if not base.exists():continue
    afetadas=set()
    for p in base.rglob('*'):
        if p.is_file() and p.stat().st_flags & flag:
            afetadas.add(p.relative_to(base).parts[0])
    for nome in sorted(afetadas):print(runtime+'/'+nome)
PYDATALESS
)"
fi

if [ "$total" -gt 0 ]; then
  for t in $TARGETS; do
    say ""
    say "→ $t"
    run mkdir -p "$ROOT/$t"
    marcar_gerado "$t" "$HC_SKILLS"
    lista_skills | while IFS= read -r s; do
      name=$(basename "$s")
      if [ ! -f "$s/SKILL.md" ]; then
        say "  ! $name — sem SKILL.md, pulando"
        continue
      fi
      if [ "$REHIDRATAR" -eq 1 ] && printf '%s\n' "$REPLICAS_DATALESS" | grep -qxF "$t/$name"; then
        # rsync também abre o destino existente: em File Provider isso pode prender.
        # Montar em pasta nova e trocar diretórios evita a leitura do stub. A cópia
        # anterior é preservada; nenhuma fonte é removida ou substituída.
        backup="$ROOT/_manifestos/rehidratar-$(date +%Y%m%d)/replicas-anteriores/$t"
        if [ "$DRY" -eq 1 ]; then
          say "  [dry-run] regenerar $t/$name em pasta nova; preservar anterior em $backup"
        else
          stage="$(mktemp -d "$ROOT/$t/.rehidratar-$name.XXXXXX")"
          rsync -a "$s/" "$stage/"
          mkdir -p "$backup"
          anterior="$(mktemp -d "$backup/$name.XXXXXX")"
          mv "$ROOT/$t/$name" "$anterior/replica"
          mv "$stage" "$ROOT/$t/$name"
        fi
      else
        run rsync "${RSYNC_ARGS[@]}" "$s/" "$ROOT/$t/$name/"
      fi
      say "  ✓ $name"
    done
  done
fi

say ""
say "→ $RT_AG_MD"
run mkdir -p "$ROOT/$RT_AG_MD"
marcar_gerado "$RT_AG_MD" "$HC_FONTE_AGENTES"
n_ag=$(find "$SRC_AGENTS" -maxdepth 1 -name '*.md' ! -name 'README.md' | wc -l | tr -d ' ')
if [ "$n_ag" -eq 0 ]; then
  say "  (nenhum agente)"
else
  find "$SRC_AGENTS" -maxdepth 1 -name '*.md' ! -name 'README.md' | sort | while IFS= read -r a; do
    run cp "$a" "$ROOT/$RT_AG_MD/$(basename "$a")"
    say "  ✓ $(basename "$a")"
  done
fi

say ""
say "→ $RT_AG_TOML  (o Codex lê TOML, não Markdown)"
# Espelho mantido à mão deriva: dois runtimes, dois agentes com o mesmo nome e conteúdo diferente.
# Por isso é gerado como os demais.
run mkdir -p "$ROOT/$RT_AG_TOML"
marcar_gerado "$RT_AG_TOML" "$HC_FONTE_AGENTES"
if [ "$n_ag" -eq 0 ]; then
  say "  (nenhum agente)"
else
  find "$SRC_AGENTS" -maxdepth 1 -name '*.md' ! -name 'README.md' | sort | while IFS= read -r a; do
    n="$(basename "$a" .md)"
    if [ "$DRY" -eq 1 ]; then
      if python3 "$AQUI/agente-para-toml.py" "$a" >/dev/null; then
        say "  [dry-run] $n.toml"
      else
        say "  ! $n — conversão falhou; espelho não seria escrito"
      fi
    else
      if python3 "$AQUI/agente-para-toml.py" "$a" > "$ROOT/$RT_AG_TOML/$n.toml.novo"; then
        mv "$ROOT/$RT_AG_TOML/$n.toml.novo" "$ROOT/$RT_AG_TOML/$n.toml"
        say "  ✓ $n.toml"
      else
        rm -f "$ROOT/$RT_AG_TOML/$n.toml.novo"
        say "  ! $n — conversão falhou; espelho ANTIGO mantido (confira antes de usar)"
      fi
    fi
  done
  # Órfão: agente que saiu da fonte não pode sobreviver no espelho.
  if [ -d "$ROOT/$RT_AG_TOML" ]; then
    find "$ROOT/$RT_AG_TOML" -maxdepth 1 -name '*.toml' 2>/dev/null | sort | while IFS= read -r tm; do
      n="$(basename "$tm" .toml)"
      if [ ! -f "$SRC_AGENTS/$n.md" ]; then
        run mv "$tm" "$HOME/.Trash/agente-orfao-$(date +%Y%m%d-%H%M%S)-$n.toml"
        say "  - $n.toml removido (sem fonte em $HC_FONTE_AGENTES; foi para a Lixeira)"
      fi
    done
  fi
fi

say ""
say "→ $RT_CMD"
run mkdir -p "$ROOT/$RT_CMD"
marcar_gerado "$RT_CMD" "$HC_FONTE_COMANDOS"
n_cmd=$(find "$SRC_COMANDOS" -maxdepth 1 -name '*.md' ! -name 'README.md' 2>/dev/null | wc -l | tr -d ' ')
if [ "$n_cmd" -eq 0 ]; then
  say "  (nenhum comando)"
else
  find "$SRC_COMANDOS" -maxdepth 1 -name '*.md' ! -name 'README.md' | sort | while IFS= read -r c; do
    run cp "$c" "$ROOT/$RT_CMD/$(basename "$c")"
    say "  ✓ /$(basename "$c" .md)"
  done
fi
# Comando que saiu ou foi renomeado na fonte não pode ficar no runtime: a cópia antiga sobrevive
# ao rename. Vai para a Lixeira (reversível), não rm.
find "$ROOT/$RT_CMD" -maxdepth 1 -name '*.md' 2>/dev/null | while IFS= read -r g; do
  b="$(basename "$g")"
  if [ ! -f "$SRC_COMANDOS/$b" ]; then
    run mv "$g" "$HOME/.Trash/comando-orfao-$(date +%Y%m%d-%H%M%S)-$b"
    say "  - /${b%.md} removido do runtime (não existe mais em $HC_FONTE_COMANDOS; foi para a Lixeira)"
  fi
done

say ""
say "→ órfãos nos runtimes"
# O rsync --delete acima é por pasta de skill: limpa arquivo velho DENTRO de uma skill, mas não
# remove a skill que saiu da fonte (fundida, renomeada) nem cópias de conflito da nuvem
# ("minha-skill 2", mesmo `name:`), que dão ao runtime duas skills iguais.
# Fonte = <fonte_skills>/<skill> + <fonte_externas>/<skill>. Vai para a Lixeira (reversível), não rm.
LIXO_RT="$HOME/.Trash/runtime-orfao-$(date +%Y%m%d-%H%M%S)"
fontes_rt="$(lista_skills | while IFS= read -r s; do basename "$s"; done | sort -u)"
for t in $TARGETS; do
  [ -d "$ROOT/$t" ] || continue
  n_or=0
  for d in "$ROOT/$t"/*/; do
    [ -d "$d" ] || continue
    name="$(basename "$d")"
    if ! printf '%s\n' "$fontes_rt" | grep -qxF "$name"; then
      run mkdir -p "$LIXO_RT/$t"
      run mv "$ROOT/$t/$name" "$LIXO_RT/$t/$name"
      say "  - $t/$name removida (sem fonte; foi para a Lixeira)"
      n_or=$((n_or + 1))
    fi
  done
  [ "$n_or" -eq 0 ] && say "  ✓ $t sem órfãos"
done

say ""
say "→ interfaces e descoberta por área"
run python3 "$AQUI/interfaces.py" --runtime --pontes
say ""

say "→ plugins externos (Claude Code)"
if command -v claude >/dev/null 2>&1; then
  # Skill externa com scripts próprios pode trazer dependências Python por máquina
  # (ex.: a suíte geo: bs4, requests, lxml). Aviso, nunca instalação automática.
  if [ -f "$ROOT/${HC_RUNTIMES_SKILLS[0]}/geo/requirements.txt" ] && ! python3 -c "import bs4, requests, lxml" >/dev/null 2>&1; then
    say "  - dependências da skill geo ausentes neste python3. Para instalar (pede aprovação):"
    say "      python3 -m pip install -r ${HC_RUNTIMES_SKILLS[0]}/geo/requirements.txt"
  fi
  instalados=$(claude plugin list 2>/dev/null || true)
  faltando=""
  # os plugins esperados vêm de .claude/settings.json (enabledPlugins), não de lista fixa aqui
  esperados="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(" ".join(k.split("@")[0] for k,v in (d.get("enabledPlugins") or {}).items() if v))' "$ROOT/.claude/settings.json" 2>/dev/null || true)"
  for pl in $esperados; do
    if printf '%s' "$instalados" | grep -q "$pl@"; then
      say "  ✓ $pl"
    else
      faltando="$faltando $pl"
    fi
  done
  if [ -n "$faltando" ]; then
    say "  - plugins ausentes nesta máquina:$faltando"
    say "    Os marketplaces estão declarados em .claude/settings.json; o Claude Code costuma"
    say "    oferecer a instalação ao abrir o projeto. Comandos manuais (nível 2, pede aprovação):"
    say "      $HC_FONTE_EXTERNAS/plugins-marketplace-ORIGEM.md (se o projeto mantiver a ficha)"
  fi
else
  say "  - CLI 'claude' não encontrada; plugins não verificados"
fi

say ""
say "→ vigia semanal (por máquina)"
if launchctl list 2>/dev/null | grep -q "com.$HC_AGENDAMENTO_PREFIXO.doctor"; then
  say "  ✓ agendado (com.$HC_AGENDAMENTO_PREFIXO.doctor) — roda o doctor toda segunda e avisa só se houver problema"
else
  say "  - não agendado nesta máquina (opcional). O launchd é por máquina, não viaja com o projeto:"
  say "      bash $HC_SCRIPTS/agendar-vigia.sh"
fi

say ""
say "Pronto. Reinicie o assistente para que ele releia as skills."
say "Conferir integridade:  bash $HC_SCRIPTS/doctor.sh"
