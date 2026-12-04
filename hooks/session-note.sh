#!/bin/sh
# SessionStart hook (Claude Code's settings.json, Codex's hooks.json): inside Herdr only ($HC_TERMINAL_ID), the
# chat's words from `ouroboros-task _session-note` (reactions.note; a Guide's settings block too), which notes on its
# terminal what it was told. Outside Herdr, or with nothing to say, it says nothing.
# After /clear or /compact an Assistant is also told where its starting instructions are (they were its first
# message): both CLIs give the hook its JSON on stdin with "source" (startup, resume, clear, compact or fork).
[ -n "${HC_TERMINAL_ID:-}" ] || exit 0
src=""
if [ ! -t 0 ]; then
  src=$(head -c 65536 | tr -d '\n' | sed -n 's/.*"source"[[:space:]]*:[[:space:]]*"\([a-z]*\)".*/\1/p')
fi
extra=""
if command -v ouroboros-task >/dev/null 2>&1; then
  extra=$(ouroboros-task _session-note "$HC_TERMINAL_ID" ${src:+--source "$src"} 2>/dev/null)
fi
[ -n "$extra" ] || exit 0
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$extra"
