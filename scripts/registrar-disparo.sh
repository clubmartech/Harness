#!/usr/bin/env bash
# Hook PreToolUse (matcher "Skill"): registra cada skill invocada no arquivo `disparos` do config
# (padrão: ia/skills/_disparos.jsonl).
#
# Por que existe: `_estado.tsv` classifica cada skill própria como firme ou prova, e a revisão
# tem duas saídas — firmar (foi usada) ou aposentar (não foi). Sem telemetria a decisão seria por
# impressão. Este registro é a única evidência de uso que não depende de ninguém lembrar.
#
# O evento InstructionsLoaded do Claude Code NÃO cobre SKILL.md (só CLAUDE.md e rules);
# a invocação de skill passa pela ferramenta Skill, e é ela que este hook observa.
# Nunca bloqueia: qualquer falha sai com 0.

AQUI="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
eval "$(python3 "$AQUI/harness_config.py" --sh 2>/dev/null)" || exit 0
LOG="$HC_RAIZ/$HC_DISPAROS"
[ -d "$HC_RAIZ/$HC_SKILLS" ] || exit 0

# O JSON do evento chega pelo stdin; ler antes de chamar o python (um heredoc o substituiria).
EVENTO="$(cat)"
printf '%s' "$EVENTO" | python3 -c '
import sys, json, datetime
try:
    ev = json.load(sys.stdin)
except Exception:
    sys.exit(0)
ti = ev.get("tool_input") or {}
skill = ti.get("skill") or ti.get("name") or ""
if not skill:
    sys.exit(0)
linha = {
    "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    "skill": skill.split(":")[-1],          # "marketing-skills:ads" -> "ads"
    "origem": skill.split(":")[0] if ":" in skill else "projeto",
    "sessao": (ev.get("session_id") or "")[:8],
}
with open(sys.argv[1], "a", encoding="utf-8") as f:
    f.write(json.dumps(linha, ensure_ascii=False) + "\n")
' "$LOG" 2>/dev/null || true
exit 0
