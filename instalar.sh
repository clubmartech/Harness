#!/usr/bin/env bash
# Instala o harness num projeto: copia este pacote para <projeto>/<pasta> (padrão: ia), cria as pastas de
# skills e mostra o que falta. Não sobrescreve: o que já existir é guardado como .<nome>.antes-<data>.
#   ./instalar.sh /caminho/do/projeto          # instala em <projeto>/ia
#   ./instalar.sh /caminho/do/projeto ai       # outra pasta (ajuste "ai_dir" no harness.config.json)
set -euo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
PROJ="$(cd "${1:?uso: ./instalar.sh /caminho/do/projeto [pasta]}" && pwd)"
PASTA="${2:-ia}"
DEST="$PROJ/$PASTA"
STAMP="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$DEST"
for item in "$AQUI"/*; do
  n="$(basename "$item")"
  case "$n" in instalar.sh|README.md|.env.example|.git|.gitignore) continue ;; esac
  if [ -e "$DEST/$n" ]; then mv "$DEST/$n" "$DEST/.$n.antes-$STAMP"; echo "  guardado: $DEST/.$n.antes-$STAMP"; fi
  cp -R "$item" "$DEST/$n"
done
if [ "$PASTA" != "ia" ]; then
  python3 - "$DEST/harness.config.json" "$PASTA" <<'EOF'
import json, sys
p, pasta = sys.argv[1], sys.argv[2]
d = json.load(open(p)); d["ai_dir"] = pasta
json.dump(d, open(p, "w"), ensure_ascii=False, indent=2)
EOF
fi
mkdir -p "$DEST/skills/proprias" "$DEST/skills/externas"
[ -e "$DEST/skills/README.md" ] || cat > "$DEST/skills/README.md" <<'EOF2'
# Skills do projeto

- `proprias/` — skills escritas para este projeto (fonte de verdade).
- `externas/` — skills de terceiros adaptadas; registre a procedência numa ficha `<nome>-ORIGEM.md`.

Depois de criar ou editar uma skill: `bash scripts/install.sh && python3 scripts/catalogo.py --gerar && bash scripts/doctor.sh`.
EOF2
chmod +x "$DEST"/scripts/*.sh 2>/dev/null || true
echo "✓ harness em $DEST"
echo
echo "Falta:"
echo "  1. Pôr suas skills em $PASTA/skills/proprias/ (e as de terceiros em $PASTA/skills/externas/)."
echo "  2. Mesclar $PASTA/settings.hooks.json na chave \"hooks\" de .claude/settings.json (ver README)."
echo "  3. bash $PASTA/scripts/install.sh && python3 $PASTA/scripts/catalogo.py --gerar && bash $PASTA/scripts/doctor.sh"
