@AGENTS.md

## Local-only, for now (Michael, 2026-12-03)

This fork (snakeherdr, `mscottnelson/ouroboros`) stays on this machine until Michael says otherwise. This overrides
AGENTS.md and any user-level rule about pushing, pull requests or CI:

- No `git push`, and no pull request, issue, comment or release on GitHub, here or upstream (`eliasstravik/shepherdr`),
  unless Michael asks for that one in the session. Fetching `origin` or `upstream` is fine.
- Local `main` is the truth, not `origin/main`: base every worktree on local `main`. Work on a local branch; Michael
  decides what merges into `main`.
- No CI runs for this work, so the checks AGENTS.md names for what you touched are the only gate: run them before you
  hand back.
