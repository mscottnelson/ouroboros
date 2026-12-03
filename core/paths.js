// Where Ouroboros keeps its own data (SHEP-141): its own `ouroboros` folders, never under Herdr's name. The one
// source is mods/tasks/bin/ouroboros_task/layout.py (the move, healing, rollback); this is its table and its shell for
// the window's mods, the service and the web app. test/test_layout.py checks both say the same.
//   config ~/.config/ouroboros        settings.json, model-picks.json
//   data   ~/.local/share/ouroboros   tasks/, artifacts/, secrets/, worktrees/, analytics/, tools.json, LAYOUT
//   state  ~/.local/state/ouroboros   service/, browser/, secret-drop/, secret-served/, cli-check.json, machine-hold.json
// OUROBOROS_HOME=<root> puts them under <root>/{config,data,state,cache}; else XDG_* are honoured. Until a machine's
// data moved (data/LAYOUT says 2) every kind is its old ~/.ouroboros path; after, the old paths link to the new ones, so
// a reader on either is right on any machine, old or new.
// Shared core: the source is core/paths.js; bin/sync-shared copies it into the mods in lib/COPIES.

export const LAYOUT = 2;
export const LEGACY = ".ouroboros";
export const ROLLBACK = ".layout-rollback";

// kind: [old path under home, base, new path under base]
export const KINDS = {
  "settings": [".ouroboros/ouroboros.json", "config", "settings.json"],
  "model-picks": [".ouroboros/model-picks.json", "config", "model-picks.json"],
  "tasks": [".ouroboros/tasks", "data", "tasks"],
  "artifacts": [".ouroboros/artifacts", "data", "artifacts"],
  "vault": [".ouroboros/vault.json", "data", "secrets/vault.json"],
  "secret-remote": [".ouroboros/secret-remote", "data", "secrets/remote"],
  "tools": [".ouroboros/tools.json", "data", "tools.json"],
  "service": [".ouroboros/ouroboros", "state", "service"],
  "browser": [".ouroboros/browser", "state", "browser"],
  "secret-drop": [".ouroboros/secret-drop", "state", "secret-drop"],
  "secret-served": [".ouroboros/secret-served", "state", "secret-served"],
  "cli-check": [".ouroboros/cli-check.json", "state", "cli-check.json"],
  "machine-hold": [".ouroboros/machine-hold.json", "state", "machine-hold.json"],
  "analytics": [".ouroboros/analytics", "data", "analytics"],
};

const abs = (p) => (typeof p === "string" && p.startsWith("/") ? p.replace(/\/+$/, "") : null);

/** { config, data, state, cache } for a home and its environment (OUROBOROS_HOME, then XDG_*, then defaults). */
export function roots(home, env = {}, mac = false) {
  const one = abs(env.OUROBOROS_HOME);
  const templates = templatesDir(home, env);
  if (one) return { config: `${one}/config`, data: `${one}/data`, state: `${one}/state`, cache: `${one}/cache`, templates };
  const x = (v, dflt) => `${abs(env[v]) ?? `${home}/${dflt}`}/ouroboros`;
  return { config: x("XDG_CONFIG_HOME", ".config"), data: x("XDG_DATA_HOME", ".local/share"), state: x("XDG_STATE_HOME", ".local/state"),
           cache: abs(env.XDG_CACHE_HOME) ? `${abs(env.XDG_CACHE_HOME)}/ouroboros` : `${home}/${mac ? "Library/Caches" : ".cache"}/ouroboros`, templates };
}

/** The role templates' folder herdr-core reads (#1182): $XDG_CONFIG_HOME/herdr-core/templates when that is set
 *  (absolute), else ~/.config/herdr-core/templates. Herdr's, not Ouroboros's: OUROBOROS_HOME doesn't move it. */
export const templatesDir = (home, env = {}) => `${abs(env.XDG_CONFIG_HOME) ?? `${home}/.config`}/herdr-core/templates`;

// The same in a shell, on the machine the command runs on (the agent's machine): sets SHEP_TEMPLATES. Put it first in
// a `sh -c` script.
export const TEMPLATES_SH = 'case "${XDG_CONFIG_HOME:-}" in /*) SHEP_TEMPLATES="${XDG_CONFIG_HOME%/}/herdr-core/templates";; '
  + '*) SHEP_TEMPLATES="$HOME/.config/herdr-core/templates";; esac\n';

/** The person's own archetypes (snakeherdr; ouroboros_task/archetypes.py own_dir), beside herdr-core's templates. */
export const archetypesDir = (home, env = {}) => `${abs(env.XDG_CONFIG_HOME) ?? `${home}/.config`}/ouroboros/archetypes`;

// The same in a shell: sets SHEP_ARCHETYPES.
export const ARCHETYPES_SH = 'case "${XDG_CONFIG_HOME:-}" in /*) SHEP_ARCHETYPES="${XDG_CONFIG_HOME%/}/ouroboros/archetypes";; '
  + '*) SHEP_ARCHETYPES="$HOME/.config/ouroboros/archetypes";; esac\n';
// A shell script that prints each file of a folder matching `glob` as "<sha256> <name>", one a line (none: nothing; no
// sha tool: an empty sha, so the file is read). `sh` sets the shell variable named `dir` to the folder.
export const listingOf = (sh, dir, glob = "*.md") => sh + `cd "$${dir}" 2>/dev/null || exit 0; for f in ${glob}; do [ -f "$f" ] || continue; `
  + 'h=$( (sha256sum "$f" 2>/dev/null || shasum -a 256 "$f" 2>/dev/null) | cut -d" " -f1); printf "%s %s\\n" "$h" "$f"; done; exit 0';
export const ARCHETYPES_LIST = listingOf(ARCHETYPES_SH, "SHEP_ARCHETYPES");
export const TEMPLATES_LIST = listingOf(TEMPLATES_SH, "SHEP_TEMPLATES");
/** A listing's output: name -> sha256 ("" when there was no sha tool), for the names `ours` accepts.
 *  @param {string} text @param {(name: string) => boolean} [ours] @returns {Map<string, string>} */
export function listed(text, ours = () => true) {
  const out = new Map();
  for (const line of String(text ?? "").split("\n")) {
    const at = line.indexOf(" "), name = at < 0 ? line : line.slice(at + 1);
    if (name && ours(name)) out.set(name, at < 0 ? "" : line.slice(0, at));
  }
  return out;
}
/** ARCHETYPES_LIST's output, archetype files only. */
export const archetypeList = (text) => listed(text, (n) => ARCHETYPE_FILE.test(n));
/** An archetype's file name, as archetypes.py reads them: nothing else in that folder is one. */
export const ARCHETYPE_FILE = /^[a-z0-9][a-z0-9-]{0,39}\.md$/;

/** Every kind's path: the new one when `migrated`, else the old one. Plus worktrees (where new ones go).
 *  @returns {ShepPaths} */
export function paths(home, env = {}, migrated = false, mac = false) {
  return pathsFrom(home, roots(home, env, mac), migrated);
}

/**
 * @typedef {{ roots: { config: string, data: string, state: string, cache?: string }, migrated: boolean, settings: string,
 *   "model-picks": string, tasks: string, artifacts: string, vault: string, "secret-remote": string, tools: string,
 *   service: string, browser: string, "secret-drop": string, "secret-served": string, "cli-check": string,
 *   "machine-hold": string, analytics: string, worktrees: string, templates: string }} ShepPaths
 */

/** The same from roots already known (what SH_PRINT printed on that machine).
 *  @param {string} home @param {{ config: string, data: string, state: string, cache?: string, templates?: string }} r @param {boolean} migrated
 *  @returns {ShepPaths} */
export function pathsFrom(home, r, migrated = false) {
  /** @type {any} */
  const out = { roots: r, migrated };
  for (const [k, [old, base, rel]] of Object.entries(KINDS)) out[k] = migrated ? `${r[base]}/${rel}` : `${home}/${old}`;
  out.worktrees = migrated ? `${r.data}/worktrees` : `${home}/.ouroboros/worktrees`;
  out.templates = r.templates ?? `${home}/.config/herdr-core/templates`;
  return out;
}

/** Whether a LAYOUT file's text (and no rollback mark) means the new layout. */
export const isMigrated = (layoutText, rolledBack = false) => !rolledBack && Number(String(layoutText ?? "").trim().split(/\s+/)[0]) >= LAYOUT;

/** A task worktree's path (any machine, any root this or an older Ouroboros made them in): kept out of the lists of
 *  folders people work in. */
export const WORKTREE_RE = /\/(\.ouroboros|ouroboros)\/worktrees\//;
export const isWorktreePath = (p) => !!p && WORKTREE_RE.test(`${p}/`);

const shVar = (k) => "SHEP_" + k.toUpperCase().replace(/-/g, "_");

// Shell (any machine, old or new, run over herdr-core): sets SHEP_CONFIG, SHEP_DATA, SHEP_STATE and one variable per
// kind (SHEP_TASKS, SHEP_SETTINGS, SHEP_ARTIFACTS, ...), each the new path once that machine's data moved, else its
// old one. Put it first in a `sh -c` script.
export const SH = [
  'if [ -n "${OUROBOROS_HOME:-}" ]; then SHEP_CONFIG="$OUROBOROS_HOME/config"; SHEP_DATA="$OUROBOROS_HOME/data"; '
    + 'SHEP_STATE="$OUROBOROS_HOME/state"; else SHEP_CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/ouroboros"; '
    + 'SHEP_DATA="${XDG_DATA_HOME:-$HOME/.local/share}/ouroboros"; SHEP_STATE="${XDG_STATE_HOME:-$HOME/.local/state}/ouroboros"; fi',
  `if [ "$(cat "$SHEP_DATA/LAYOUT" 2>/dev/null | cut -c1)" = "${LAYOUT}" ] && [ ! -e "$HOME/${LEGACY}/${ROLLBACK}" ]; then`,
  Object.entries(KINDS).map(([k, [, b, rel]]) => `${shVar(k)}="$SHEP_${b.toUpperCase()}/${rel}";`).join(" "),
  "else",
  Object.entries(KINDS).map(([k, [old]]) => `${shVar(k)}="$HOME/${old}";`).join(" "),
  "fi",
].join("\n") + "\n";

// Python (3.8+), for scripts run on another machine (python3 -c): SHEP(".ouroboros/vault.json") is that path on that
// machine, new or old as it is there. Needs `import os`. The same text as layout.py's PY (test/test_layout.py checks).
const pyTable = "{" + Object.values(KINDS).map(([old, b, rel]) => `'${old}': ('${b}', '${rel}')`).join(", ") + "}";
export const PY = `
def SHEP(rel, _t=${pyTable}):
    H, E = os.path.expanduser("~"), os.environ
    a = lambda v: E.get(v) if (E.get(v) or "").startswith("/") else None
    one = a("OUROBOROS_HOME")
    R = dict((k, os.path.join(one, k)) for k in ("config", "data", "state")) if one else {
        "config": os.path.join(a("XDG_CONFIG_HOME") or os.path.join(H, ".config"), "ouroboros"),
        "data": os.path.join(a("XDG_DATA_HOME") or os.path.join(H, ".local", "share"), "ouroboros"),
        "state": os.path.join(a("XDG_STATE_HOME") or os.path.join(H, ".local", "state"), "ouroboros")}
    try:
        with open(os.path.join(R["data"], "LAYOUT")) as f:
            on = int((f.read().split() or ["0"])[0]) >= ${LAYOUT} and not os.path.lexists(os.path.join(H, "${LEGACY}", "${ROLLBACK}"))
    except (OSError, ValueError):
        on = False
    if on:
        for old, (base, new) in _t.items():
            if rel == old or rel.startswith(old + "/"):
                return os.path.join(R[base], new + rel[len(old):])
    return os.path.join(H, rel)
`;

/** A script that prints this machine's paths as JSON, for callers with no environment of their own (the window). */
export const SH_PRINT = SH + TEMPLATES_SH + 'printf \'{"home":"%s","config":"%s","data":"%s","state":"%s","templates":"%s","on":%s}\\n\' "$HOME" "$SHEP_CONFIG" "$SHEP_DATA" "$SHEP_STATE" "$SHEP_TEMPLATES" '
  + `"$( [ "$SHEP_TASKS" = "$SHEP_DATA/tasks" ] && echo true || echo false )"`;
