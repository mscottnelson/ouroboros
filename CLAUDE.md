@AGENTS.md

## A long-lived local fork (Michael, 2026-12-03)

This fork (snakeherdr, `mscottnelson/ouroboros`) is an ongoing exploration kept on this machine. The design it builds
toward is [docs/ouroboros.md](docs/ouroboros.md). This overrides AGENTS.md and any user-level rule about commits,
merges, pushing, pull requests or CI:

- Commit at every reasonable checkpoint without asking: a step whose checks pass, a working slice, a design change.
  Work on a local branch in a worktree based on local `main`, and merge it into `main` yourself once its checks pass.
  Never rewrite `main`'s history or force anything.
- No `git push`, and no pull request, issue, comment or release on GitHub, here or upstream (`eliasstravik/shepherdr`),
  unless Michael asks for that one in the session. Fetching `origin` or `upstream` is fine.
- Local `main` is the truth, not `origin/main`.
- No CI runs, so the checks AGENTS.md names for what you touched are the only gate: run them before each merge.
- Shepherdr upstream: `.claude/hooks/upstream-checkin.sh` fetches it weekly at a session's start and says what `main`
  hasn't taken. Report and recommend; taking upstream changes is Michael's call.
