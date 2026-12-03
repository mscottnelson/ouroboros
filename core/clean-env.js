// Agents never inherit a parent Claude Code session (SHEP-86). herdr-core's holder keeps the environment of whatever
// started it, and every terminal it runs gets that: a holder started from inside Claude Code hands each agent
// CLAUDECODE, CLAUDE_PID and CLAUDE_CODE_CHILD_SESSION, SESSION_ID, MESSAGING_*… Claude Code then turns transcript
// saving off ("inherited CLAUDE_CODE_CHILD_SESSION marker", the web Chat can't find the conversation) and skips the
// folder-trust prompt. hc can only add variables, never remove them, so each launch starts with this shell line:
// it unsets CLAUDECODE, CLAUDE_PID and CLAUDE_CODE_*, keeping the person's own Claude Code config
// (CLAUDE_CODE_USE_BEDROCK, _SKIP_*, _DISABLE_*, _OAUTH_TOKEN…, and CLAUDE_CONFIG_DIR, which never matches).
// POSIX sh (sed -E and grep -E work on GNU and macOS). The same line is in ouroboros-task (launch.py CLEAN_ENV) and
// mods/coordinator/restart.sh; test/test_repo.py keeps them equal.
export const CLEAN_ENV = `for v in $(env | sed -nE 's/^(CLAUDECODE|CLAUDE_PID|CLAUDE_CODE_[A-Za-z0-9_]+)=.*/\\1/p' | grep -vE '^CLAUDE_CODE_(USE|SKIP|DISABLE|ENABLE|MAX|OAUTH|CLIENT|API)_'); do unset "$v"; done;`;

// Where agent CLIs install, after the holder's own PATH (which keeps its order): a holder started over ssh, as on a
// linked Mac, has only /usr/bin:/bin:/usr/sbin:/sbin, and claude's native installer, hc and ouroboros-task live in
// ~/.local/bin, Homebrew's in /opt/homebrew/bin or /usr/local/bin (GitHub #839: "exec: claude: not found").
export const AGENT_PATH = `PATH="\${PATH:+$PATH:}$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"; export PATH;`;

/** A template's `command:` (run by hc under sh -c) that clears those first, finds the agent where it installs, then
 *  execs the command (so the terminal's program is the agent, never sh: on dash the shell would otherwise stay). An
 *  `exec` it had is kept once. */
export const cleanCommand = (cmd) => `${CLEAN_ENV} ${AGENT_PATH} exec ${String(cmd).trim().replace(/^exec\s+/, "")}`;

// MCP Apps (docs/mcp-apps.md): before the agent starts, `ouroboros-mcp --wrap` puts each of its stdio MCP servers behind
// ouroboros-mcp, the folder's own .mcp.json or .codex/config.toml ones too (service/mcp/wrap.ts), with the agent's own
// launch flags; it decides itself whether MCP Apps is on there. Run after AGENT_PATH, with the command in "$@";
// no ouroboros-mcp, or any failure: the command as it was. The same line is in service/restart.sh (test/test_repo.py
// keeps them equal); ouroboros-task runs `ouroboros-mcp --wrap --json` itself (launch.py mcp_wrap).
export const MCP_WRAP = `w=$(ouroboros-mcp --wrap -- "$@" 2>/dev/null) && [ -n "$w" ] && eval "set -- $w";`;

// Who the agent is for ouroboros-mcp --wrap (the managed MCP set, docs/mcp-apps.md): a template's command runs for a Guide,
// so it says so; the same words are in service/restart.sh (rolewrap, with the role there; test/test_restart.py keeps
// them equal), and ouroboros-task sets OUROBOROS_ROLE=worker|helper|reviewer itself (launch.py mcp_wrap).
export const GUIDE_ROLE = `OUROBOROS_ROLE=guide; export OUROBOROS_ROLE;`;

// Context hooks (docs/ouroboros.md): `ouroboros-task _ouro-wrap` puts the dispatcher on the agent's own launch flags
// (--settings, -c), never in its config files. Run after AGENT_PATH, with the command in "$@"; no ouroboros-task, or any
// failure: the command as it was. The same line is in service/restart.sh (test/test_restart.py keeps them equal);
// ouroboros-task adds them itself (launch.py, ouro.hooks_argv).
export const HOOK_WRAP = `w=$(ouroboros-task _ouro-wrap -- "$@" 2>/dev/null) && [ -n "$w" ] && eval "set -- $w";`;

/** cleanCommand with the context hooks and the agent's MCP servers behind ouroboros-mcp: its words go to "$@" first
 *  (HOOK_WRAP, MCP_WRAP), after the Guide's role (GUIDE_ROLE) */
export const wrappedCommand = (cmd) => `${CLEAN_ENV} ${AGENT_PATH} ${GUIDE_ROLE} set -- ${String(cmd).trim().replace(/^exec\s+/, "")}; ${HOOK_WRAP} ${MCP_WRAP} exec "$@"`;
