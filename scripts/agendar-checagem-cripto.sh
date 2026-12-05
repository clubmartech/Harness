#!/usr/bin/env bash
# Instala (ou remove) o agendamento semanal do checagem-cripto.py via launchd.
# Mesmo desenho do agendar-vigia.sh (applet por causa do TCC do macOS).
#
# launchd, e não /schedule: agendamento que toca arquivo desta máquina precisa
# rodar NESTA máquina — routine na nuvem não vê o disco local nem a pasta sincronizada.
#
# Uso:  bash <scripts>/agendar-checagem-cripto.sh            # instala: segunda, 9h10
#       bash <scripts>/agendar-checagem-cripto.sh --remover  # desinstala
#       bash <scripts>/agendar-checagem-cripto.sh --status    # mostra se está carregado
#
# O plist mora em ~/Library/LaunchAgents (fora do projeto, POR MÁQUINA) porque
# contém o caminho absoluto, que muda de usuário para usuário.
#
# ATENÇÃO (macOS): um job do launchd chamando /bin/bash direto numa pasta protegida (Documents,
# iCloud Drive, Google Drive...) pode receber "Operation not permitted" (privacidade/TCC: só um
# APP pode ter permissão à pasta).
# Por isso o job chama um applet ("<prefixo> Cripto.app", em ~/.$PREFIXO/cripto/),
# que roda o checagem-cripto.py. Na primeira execução o macOS pergunta se o app pode acessar a
# pasta: clique em Permitir (uma vez por máquina).

set -uo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
eval "$(python3 "$AQUI/harness_config.py" --sh)" || exit 1
PREFIXO="$HC_AGENDAMENTO_PREFIXO"
LABEL="com.$PREFIXO.cripto"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
VIGIA="$AQUI/checagem-cripto.py"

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
      echo "  log:    $HOME/Library/Logs/$PREFIXO-cripto.log"
    else
      echo "- não carregado. Instale com: bash <scripts>/agendar-checagem-cripto.sh"
    fi
    exit 0
    ;;
esac

[ -f "$VIGIA" ] || { echo "! checagem-cripto.py não encontrado em $AQUI"; exit 1; }
mkdir -p "$(dirname "$PLIST")"

APPDIR="$HOME/.$PREFIXO/cripto"
APP="$APPDIR/$PREFIXO Cripto.app"
APPBIN="$APP/Contents/MacOS/applet"
mkdir -p "$APPDIR"
if [ ! -x "$APPBIN" ]; then
  osacompile -o "$APP" -e "do shell script \"/usr/bin/python3 '$VIGIA' --registrar --notificar >> '$HOME/Library/Logs/$PREFIXO-cripto.out' 2>> '$HOME/Library/Logs/$PREFIXO-cripto.err'; true\"" \
    || { echo "! osacompile falhou"; exit 1; }
  # app em segundo plano (sem ícone no Dock) e com identificador próprio
  /usr/libexec/PlistBuddy -c "Add :LSUIElement bool true" "$APP/Contents/Info.plist" 2>/dev/null
  /usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier com.$PREFIXO.cripto" "$APP/Contents/Info.plist" 2>/dev/null \
    || /usr/libexec/PlistBuddy -c "Add :CFBundleIdentifier string com.$PREFIXO.cripto" "$APP/Contents/Info.plist"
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
    <key>Minute</key><integer>10</integer>
  </dict>
  <key>RunAtLoad</key><false/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/$PREFIXO-cripto.out</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/$PREFIXO-cripto.err</string>
</dict>
</plist>
PLISTEOF

launchctl unload "$PLIST" 2>/dev/null
if launchctl load "$PLIST" 2>/dev/null; then
  echo "✓ agendado: toda segunda, 9h10 — $LABEL"
  echo "  script: $VIGIA"
  echo "  applet: $APP"
  echo "  1ª vez: o macOS pode pedir permissão de acesso à pasta — clique em Permitir"
  echo "  log:    $HOME/Library/Logs/$PREFIXO-cripto.log"
  echo "  remover: bash <scripts>/agendar-checagem-cripto.sh --remover"
else
  echo "! launchctl load falhou. O plist está em $PLIST — carregue à mão:"
  echo "  launchctl load \"$PLIST\""
  exit 1
fi
