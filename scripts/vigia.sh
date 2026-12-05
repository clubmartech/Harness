#!/usr/bin/env bash
# Roda o doctor.sh sem ninguém pedir e AVISA SÓ QUANDO HÁ PROBLEMA.
#
# Existe porque o doctor só acusa quando alguém o roda — e a data de revisão das
# skills em prova (estado_skills no config) vence sem que ninguém esteja olhando.
#
# Uso:   bash <scripts>/vigia.sh            # roda e avisa se houver '!'
#        bash <scripts>/vigia.sh --sempre   # notifica mesmo quando está tudo certo
#
# Instalação do agendamento semanal: bash <scripts>/agendar-vigia.sh
# Log: ~/Library/Logs/<agendamento.prefixo>-doctor.log (prefixo no harness.config.json; padrão harness)

set -uo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
eval "$(python3 "$AQUI/harness_config.py" --sh)" || exit 0
ROOT="$HC_RAIZ"
PREFIXO="$HC_AGENDAMENTO_PREFIXO"
LOG="$HOME/Library/Logs/$PREFIXO-doctor.log"
mkdir -p "$(dirname "$LOG")"

# Portão do loop (roles/07-engenharia-de-loop.md): chave geral ou circuito aberto → não roda.
LOOPS="$AQUI/loops.py"
if [ -f "$LOOPS" ] && ! python3 "$LOOPS" --checar vigia-doctor >/dev/null 2>&1; then
  echo "── $(date '+%F %T')  vigia parado no portão: $(python3 "$LOOPS" --checar vigia-doctor 2>&1)" >> "$LOG"
  exit 0
fi

saida="$(bash "$AQUI/doctor.sh" 2>&1)"; st_doctor=$?
problemas="$(printf '%s\n' "$saida" | grep '^  !' || true)"
n=$(printf '%s\n' "$problemas" | grep -c '^  !' || true)

# Diário do loop: rodada limpa é 'vazio'; com alerta, 'escalou' (o humano é avisado);
# doctor que nem terminou é 'falha' — três seguidas abrem o circuito.
if [ -f "$LOOPS" ]; then
  if [ -z "$saida" ] || ! printf '%s\n' "$saida" | grep -q 'Tudo certo\|ponto(s) de atenção'; then
    python3 "$LOOPS" --registrar vigia-doctor --resultado falha --resumo "doctor não terminou" \
      --erro "doctor.sh saiu $st_doctor sem resumo final" >/dev/null 2>&1
  elif [ "$n" -gt 0 ]; then
    python3 "$LOOPS" --registrar vigia-doctor --resultado escalou --escalacoes "$n" \
      --resumo "$n ponto(s): $(printf '%s\n' "$problemas" | head -1 | sed 's/^  ! //' | cut -c1-100)" \
      --evidencia "doctor.sh completo" >/dev/null 2>&1
  else
    python3 "$LOOPS" --registrar vigia-doctor --resultado vazio --resumo "tudo certo" \
      --evidencia "doctor.sh completo" >/dev/null 2>&1
  fi
fi
# Telemetria de disparo (catalogo.py --validar, via doctor): é o dado que a revisão das skills
# em prova precisa. Entra no log toda semana para existir série, não impressão.
telemetria="$(printf '%s\n' "$saida" | grep -E 'telemetria|em prova sem nenhum disparo' || true)"

# Doctor que não terminou (arquivo ainda não baixado da nuvem, erro de permissão) NÃO é "0 pontos": é falha.
falhou=0
if [ -z "$saida" ] || ! printf '%s\n' "$saida" | grep -q 'Tudo certo\|ponto(s) de atenção'; then falhou=1; fi
cabeca="$n ponto(s) de atenção"
[ "$falhou" -eq 1 ] && cabeca="FALHA: doctor não terminou — $(printf '%s\n' "$saida" | head -1 | cut -c1-160)"

{
  echo "── $(date '+%F %T')  $cabeca"
  [ -n "$problemas" ] && printf '%s\n' "$problemas"
  [ -n "$telemetria" ] && printf '%s\n' "$telemetria"
} >> "$LOG"

# log não cresce para sempre
if [ "$(wc -l < "$LOG")" -gt 800 ]; then
  tail -400 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi

avisa() { # avisa <titulo> <texto>
  command -v osascript >/dev/null 2>&1 || return 0
  osascript -e "display notification \"$2\" with title \"$1\"" >/dev/null 2>&1 || true
}

if [ "$falhou" -eq 1 ]; then
  avisa "$PREFIXO · doctor NÃO RODOU" "$(printf '%s' "$saida" | head -1 | tr -d '"' | cut -c1-140)"
  echo "FALHA: doctor não terminou — $(date '+%F %T')"
  exit 2
fi

if [ "$n" -gt 0 ]; then
  primeiro="$(printf '%s\n' "$problemas" | head -1 | sed 's/^  ! //; s/"/ /g' | cut -c1-140)"
  avisa "$PREFIXO · doctor" "$n ponto(s): $primeiro"
  printf '%s\n' "$saida"
  exit 1
fi

[ "${1:-}" = "--sempre" ] && avisa "$PREFIXO · doctor" "tudo certo"
echo "tudo certo — $(date '+%F %T')"
