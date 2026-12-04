#!/bin/bash
# SessionStart (startup): once a week, fetch Shepherdr (the `upstream` remote) and say what main hasn't taken.
# The stamp lives in the shared git dir, so every worktree shares one check-in. Taking changes is the maintainer's call.
set -u
[ -n "${SHEPHERDR_BROWSER_TASK:-}${OUROBOROS_BROWSER_TASK:-}" ] && exit 0   # a task's worker
cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null && git remote get-url upstream >/dev/null 2>&1 || exit 0
days=${OURO_UPSTREAM_DAYS:-7}
stamp="$(git rev-parse --git-common-dir)/ouroboros-upstream-checkin"
now=$(date +%s)
[ $((now - $(cat "$stamp" 2>/dev/null || echo 0))) -ge $((days * 86400)) ] || exit 0
retry() { echo $((now - (days - 1) * 86400)) > "$stamp"; exit 0; }   # offline: try again tomorrow, never stall a start
git fetch -q upstream 2>/dev/null & pid=$!
for _ in $(seq 40); do kill -0 "$pid" 2>/dev/null || break; sleep 0.25; done
kill -0 "$pid" 2>/dev/null && { kill "$pid"; retry; }
wait "$pid" || retry
echo "$now" > "$stamp"
n=$(git rev-list --count main..upstream/main 2>/dev/null) && [ "$n" -gt 0 ] || exit 0
ver() { git show "$1:package.json" 2>/dev/null | sed -n 's/^ *"version": *"\([^"]*\)".*/\1/p'; }
echo "Shepherdr check-in (weekly): upstream/main has $n commit$([ "$n" = 1 ] || echo s) this fork's main hasn't taken, Shepherdr $(ver main) -> $(ver upstream/main). At a natural pause, tell the person in one line and offer to go through them for what is worth taking (\`git log --oneline main..upstream/main\`, upstream's CHANGELOG.md). Taking them is their call; bin/rename-upstream's header says how."
