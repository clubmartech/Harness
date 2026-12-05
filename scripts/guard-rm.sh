#!/usr/bin/env bash
# Hook PreToolUse (Bash): recusa `rm` com alvo dentro do projeto.
#
# Por que existe: a regra "nada apagado em definitivo; descarte vai para a Lixeira" vivia só em
# texto (roles/01-guardrails.md). Instrução depende de o modelo lembrar; hook não. Uma exclusão
# em massa numa pasta sincronizada pode custar skills inteiras. Este hook torna a regra preventiva:
# o descarte passa a ser `mv <alvo> ~/.Trash/`, que é reversível.
#
# Libera: temporários (/tmp, /private/tmp, /var/folders, $TMPDIR) e a própria Lixeira.
# Bloqueia: rm com alvo absoluto dentro de $CLAUDE_PROJECT_DIR, ou com alvo relativo quando o
# comando roda dentro do projeto. Nunca bloqueia por erro de leitura: qualquer falha sai com 0.

PROJ="${CLAUDE_PROJECT_DIR:-}"
[ -z "$PROJ" ] && exit 0
EVENTO="$(cat)"
printf '%s' "$EVENTO" | PROJ="$PROJ" python3 -c '
import json, os, shlex, sys
try:
    ev = json.load(sys.stdin)
except Exception:
    sys.exit(0)
cmd = (ev.get("tool_input") or {}).get("command") or ""
cwd = ev.get("cwd") or os.getcwd()
proj = os.path.realpath(os.environ["PROJ"])
livres = ("/tmp/", "/private/tmp/", "/var/folders/", os.path.expanduser("~/.Trash"))
tmp = os.environ.get("TMPDIR")
if tmp:
    livres += (os.path.realpath(tmp),)
dentro = lambda p: p == proj or p.startswith(proj + os.sep)
# separa comandos encadeados e procura "rm" como comando
for sep in ("&&", "||", ";", "|", "\n"):
    cmd = cmd.replace(sep, " ;; ")
try:
    tokens = shlex.split(cmd, posix=True)
except ValueError:
    sys.exit(0)
i = 0
while i < len(tokens):
    t = tokens[i]
    inicio = i == 0 or tokens[i - 1] == ";;" or tokens[i - 1] in ("sudo", "command", "xargs")
    if os.path.basename(t) == "rm" and inicio:
        j = i + 1
        while j < len(tokens) and tokens[j] != ";;":
            alvo = tokens[j]
            j += 1
            if alvo.startswith("-"):
                continue
            alvo = os.path.expanduser(os.path.expandvars(alvo))
            absoluto = os.path.realpath(alvo if os.path.isabs(alvo) else os.path.join(cwd, alvo))
            if absoluto.startswith(livres) or any(absoluto.startswith(os.path.realpath(l)) for l in livres):
                continue
            if dentro(absoluto):
                print("BLOQUEADO: rm apaga em definitivo dentro do projeto (" + alvo + "). "
                      "Descarte vai para a Lixeira: mv <alvo> ~/.Trash/ (roles/01-guardrails.md).", file=sys.stderr)
                sys.exit(2)
        i = j
    i += 1
sys.exit(0)
'
