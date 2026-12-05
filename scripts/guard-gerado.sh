#!/usr/bin/env bash
# Hook PreToolUse (Write|Edit): recusa escrita em pasta GERADA pelo instalador.
#
# O marcador _GERADO-NAO-EDITAR.txt (escrito por install.sh na raiz de cada alvo) era
# lido por gente e pelo doctor.sh — depois do fato. Este hook o torna preventivo: sobe do
# arquivo alvo até a raiz e bloqueia (exit 2) se encontrar o marcador, apontando o
# canônico. Viaja com o projeto: vale em qualquer máquina que o abra.

MARK="_GERADO-NAO-EDITAR.txt"
path=$(python3 -c 'import sys,json; print(json.load(sys.stdin).get("tool_input",{}).get("file_path",""))' 2>/dev/null)
[ -z "$path" ] && exit 0
dir=$(dirname "$path")
while [ "$dir" != "/" ] && [ -n "$dir" ]; do
  if [ -f "$dir/$MARK" ]; then
    origem=$(grep -m1 -E '^\s*origem' "$dir/$MARK" 2>/dev/null | sed 's/^[^:]*: *//')
    echo "BLOQUEADO: '$path' está em pasta GERADA ($dir). Edite o canônico${origem:+ em '$origem'} e rode o install.sh do harness (pasta scripts/)." >&2
    exit 2
  fi
  dir=$(dirname "$dir")
done
exit 0
