#!/usr/bin/env bash
# Instala (ou remove) o agendamento semanal do vigia.sh via launchd.
#
# launchd, e não /schedule: agendamento que toca arquivo desta máquina precisa
# rodar NESTA máquina — routine na nuvem não vê o disco local nem a pasta sincronizada.
#
# Uso:  bash <scripts>/agendar-vigia.sh            # instala: segunda, 9h
#       bash <scripts>/agendar-vigia.sh --remover  # desinstala
#       bash <scripts>/agendar-vigia.sh --status    # mostra se está carregado
#
# O plist mora em ~/Library/LaunchAgents (fora do projeto, POR MÁQUINA) porque
# contém o caminho absoluto, que muda de usuário para usuário.
#
# ATENÇÃO (macOS): um job do launchd chamando /bin/bash direto numa pasta protegida (Documents,
# iCloud Drive, Google Drive...) pode receber "Operation not permitted" (privacidade/TCC: só um
# APP pode ter permissão à pasta).
# Por isso o job chama um applet ("<prefixo> Vigia.app", em ~/.$PREFIXO/vigia/),
# que roda o vigia.sh. Na primeira execução o macOS pergunta se o app pode acessar a
# pasta: clique em Permitir (uma vez por máquina).

set -uo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
eval "$(python3 "$AQUI/harness_config.py" --sh)" || exit 1
PREFIXO="$HC_AGENDAMENTO_PREFIXO"
LABEL="com.$PREFIXO.doctor"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
VIGIA="$AQUI/vigia.sh"

case "${1:-}" in
  --remover)
    launchctl unload "$PLIST" 2>/dev/null
    rm -f "$PLIST"
    echo "✓ agendamento removido ($LABEL)"
    exit 0
    ;;
  --status)
    if launchctl list 2>/dev/null | grep -q "$LABEL"; then
      echo "✓ carregado: $LABEL"
      echo "  plist:  $PLIST"
      echo "  log:    $HOME/Library/Logs/$PREFIXO-doctor.log"
    else
      echo "- não carregado. Instale com: bash <scripts>/agendar-vigia.sh"
    fi
    exit 0
    ;;
esac

[ -f "$VIGIA" ] || { echo "! vigia.sh não encontrado em $AQUI"; exit 1; }
mkdir -p "$(dirname "$PLIST")"

APPDIR="$HOME/.$PREFIXO/vigia"
APP="$APPDIR/$PREFIXO Vigia.app"
APPBIN="$APP/Contents/MacOS/applet"
mkdir -p "$APPDIR"
if [ ! -x "$APPBIN" ]; then
  osacompile -o "$APP" -e "do shell script \"/bin/bash '$VIGIA' >> '$HOME/Library/Logs/$PREFIXO-doctor.out' 2>> '$HOME/Library/Logs/$PREFIXO-doctor.err'; true\"" \
    || { echo "! osacompile falhou"; exit 1; }
  # app em segundo plano (sem ícone no Dock) e com identificador próprio
  /usr/libexec/PlistBuddy -c "Add :LSUIElement bool true" "$APP/Contents/Info.plist" 2>/dev/null
  /usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier com.$PREFIXO.vigia" "$APP/Contents/Info.plist" 2>/dev/null \
    || /usr/libexec/PlistBuddy -c "Add :CFBundleIdentifier string com.$PREFIXO.vigia" "$APP/Contents/Info.plist"
  codesign --force --sign - "$APP" >/dev/null 2>&1
fi
[ -x "$APPBIN" ] || { echo "! applet não foi criado em $APP"; exit 1; }

cat > "$PLIST" <<PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$APPBIN</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Weekday</key><integer>1</integer>
    <key>Hour</key><integer>9</integer>
    <key>Minute</key><integer>0</integer>
  </dict>
  <key>RunAtLoad</key><false/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/$PREFIXO-doctor.out</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/$PREFIXO-doctor.err</string>
</dict>
</plist>
PLISTEOF

launchctl unload "$PLIST" 2>/dev/null
if launchctl load "$PLIST" 2>/dev/null; then
  echo "✓ agendado: toda segunda, 9h — $LABEL"
  echo "  script: $VIGIA"
  echo "  applet: $APP"
  echo "  1ª vez: o macOS pode pedir permissão de acesso à pasta — clique em Permitir"
  echo "  log:    $HOME/Library/Logs/$PREFIXO-doctor.log"
  echo "  remover: bash <scripts>/agendar-vigia.sh --remover"
else
  echo "! launchctl load falhou. O plist está em $PLIST — carregue à mão:"
  echo "  launchctl load \"$PLIST\""
  exit 1
fi
