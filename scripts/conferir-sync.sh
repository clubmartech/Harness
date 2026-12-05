#!/usr/bin/env bash
# Guarda OPCIONAL de sincronização: confere que o disco reflete a nuvem ANTES de install.sh,
# doctor.sh e catalogo.py confiarem no que leem pelo sistema de arquivos.
#
# Só faz sentido quando o projeto vive numa pasta sincronizada por nuvem (Google Drive, Dropbox,
# OneDrive...), que transmite sob demanda e atrasa a fila: o disco pode mostrar pastas vazias
# enquanto a nuvem já tem tudo, e um instalador com `rsync --delete` congelaria o erro. Um
# verificador que roda sobre estado falso devolve "tudo certo" para o que está quebrado.
#
# DESLIGADA POR PADRÃO: sem `sincronizacao.ativa: true` em harness.config.json (ou HARNESS_SYNC=1)
# sai 0 sem fazer nada, então quem chama (install.sh, doctor.sh, catalogo.py) segue normalmente.
#
# Ligada, compara a lista de pastas e a contagem de SKILL.md em fonte_skills e fonte_externas, e a
# lista de arquivos em fonte_agentes e fonte_comandos, entre o disco e o rclone. Sem rclone ou sem
# o remote configurado, declara inconclusivo e bloqueia (exit 2) — guarda, não adorno.
#
# Remote: `sincronizacao.remote` no config ou HARNESS_RCLONE (ex.: "meudrive:Projeto/").
# Teto de tempo por leitura: `sincronizacao.teto_s` ou HARNESS_TETO (padrão 60).
#
# Uso:  bash <scripts>/conferir-sync.sh          # exit 0 = em dia ou desligada, 2 = divergente/inconclusiva

set -u
set -o pipefail
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
eval "$(python3 "$AQUI/harness_config.py" --sh)" || { echo "  ! config do harness ilegível"; exit 2; }
ROOT="$HC_RAIZ"

if [ "$HC_SYNC_ATIVA" != "1" ]; then
  echo "  - guarda de sincronização desligada (sincronizacao.ativa=false em harness.config.json)"
  exit 0
fi

REMOTE="$HC_SYNC_REMOTE"
TETO="${HARNESS_TETO:-$HC_SYNC_TETO}"
# macOS não tem `timeout`; perl com alarm serve
com_teto() { perl -e 'alarm shift; exec @ARGV' "$TETO" "$@"; }

if [ "$HC_SYNC_METODO" != "rclone" ]; then
  echo "  ! método de sincronização desconhecido: $HC_SYNC_METODO (use rclone)"
  exit 2
fi
if [ -z "$REMOTE" ]; then
  echo "  ! sincronia NÃO VERIFICADA: remote não informado (sincronizacao.remote ou HARNESS_RCLONE)"
  exit 2
fi
if ! command -v rclone >/dev/null 2>&1; then
  echo "  ! sincronia NÃO VERIFICADA: rclone ausente; geração bloqueada para proteger as fontes"
  exit 2
fi
NOME_REMOTE="${REMOTE%%:*}"
if ! com_teto rclone listremotes 2>/dev/null | grep -Fx "${NOME_REMOTE}:" >/dev/null ; then
  echo "  ! sincronia NÃO VERIFICADA: remote rclone '${NOME_REMOTE}' não configurado"
  exit 2
fi

divergente=0
for area in "$HC_FONTE_SKILLS" "$HC_FONTE_EXTERNAS" "$HC_FONTE_AGENTES" "$HC_FONTE_COMANDOS"; do
  bruto="$(cd "$ROOT/$area" 2>/dev/null && com_teto find . -mindepth 1 -maxdepth 1 -type d ! -name '_*' ! -name '.*' 2>/dev/null)"; st=$?
  if [ "$st" -ne 0 ]; then   # alarm mata o find com SIGALRM (142); pasta vazia sai com 0
    echo "  ! $area — o disco não respondeu em ${TETO}s (fila da nuvem materializando?) — tratado como divergente"
    divergente=1
    continue
  fi
  local_dirs="$(printf '%s\n' "$bruto" | sed 's|^\./||' | grep -v '^$' | sort)"
  nuvem_dirs="$(com_teto rclone lsf "${REMOTE}${area}" --dirs-only --max-depth 1 2>/dev/null | sed 's|/$||' | awk '!/^[_.]/ && NF' | sort)"; st=$?   # mesmo filtro do find local (! -name '_*' ! -name '.*')
  if [ "$st" -ne 0 ]; then
    echo "  ! $area — leitura da nuvem inconclusiva (erro ou timeout)"
    divergente=1
    continue
  fi
  if [ "$local_dirs" != "$nuvem_dirs" ]; then
    so_local="$(comm -23 <(printf '%s\n' "$local_dirs") <(printf '%s\n' "$nuvem_dirs") | tr '\n' ' ')"
    so_nuvem="$(comm -13 <(printf '%s\n' "$local_dirs") <(printf '%s\n' "$nuvem_dirs") | tr '\n' ' ')"
    echo "  ! $area — pastas divergem entre disco e nuvem"
    [ -n "$so_local" ] && echo "      só no disco : $so_local"
    [ -n "$so_nuvem" ] && echo "      só na nuvem : $so_nuvem"
    divergente=1
    continue
  fi
  case "$area" in
  "$HC_FONTE_AGENTES"|"$HC_FONTE_COMANDOS")
    local_files="$(com_teto find "$ROOT/$area" -mindepth 1 -maxdepth 1 -type f ! -name '_*' ! -name '.*' -exec basename {} \; | sort)"; st_local=$?
    nuvem_files="$(com_teto rclone lsf "${REMOTE}${area}" --files-only --max-depth 1 2>/dev/null | awk '!/^[_.]/ && NF' | sort)"; st_nuvem=$?
    if [ "$st_local" -ne 0 ] || [ "$st_nuvem" -ne 0 ]; then
      echo "  ! $area — inventário de arquivos inconclusivo"
      divergente=1
    elif [ "$local_files" != "$nuvem_files" ]; then
      echo "  ! $area — arquivos diretos divergem entre disco e nuvem"
      divergente=1
    fi
  ;;
  *)
    n_local="$(com_teto find "$ROOT/$area" -mindepth 2 -maxdepth 2 -name SKILL.md 2>/dev/null | wc -l | tr -d ' ')"; st_local=$?
    # Mesmo escopo do find local: apenas <skill>/SKILL.md, nunca históricos em references/.
    n_nuvem="$(com_teto rclone lsf "${REMOTE}${area}" --files-only -R --fast-list --max-depth 2 --include '*/SKILL.md' 2>/dev/null | awk 'NF && $0 !~ /^[_.]/' | wc -l | tr -d ' ')"; st_nuvem=$?
    if [ "$st_local" -ne 0 ] || [ "$st_nuvem" -ne 0 ]; then
      echo "  ! $area — contagem inconclusiva (erro ou timeout)"
      divergente=1
      continue
    fi
    if [ "$n_local" != "$n_nuvem" ]; then
      echo "  ! $area — SKILL.md: $n_local no disco, $n_nuvem na nuvem (fila da nuvem atrasada?)"
      divergente=1
    fi
  ;; esac
done

if [ "$divergente" -eq 0 ]; then
  echo "  ✓ inventário de pastas, arquivos de agentes/comandos e contagem de skills conferidos; conteúdo não comparado"
  exit 0
fi
echo "  ! NÃO confie em install.sh, doctor.sh ou catalogo.py até a fila da nuvem esvaziar."
echo "    Conferir de novo: bash $HC_SCRIPTS/conferir-sync.sh"
exit 2
