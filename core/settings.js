// Ouroboros settings' rows as data: each row's key in ~/.config/ouroboros/settings.json, its words and its choices, and every
// title, line and button word the window's Settings say (mods/ouroboros-settings), so the window, the service and the
// web app's Settings say the same. ouroboros-task reads the file (ouroboros_task/settings.py: settings_for); its defaults are
// DEFAULTS there and here.
// Shared core: the source is core/settings.js; bin/sync-shared copies it into the mods in lib/COPIES.
import { NAMES, levelName, current, rowFor, menuFor, permAcross, speedName, speedFor } from "./agents.js";
import { SERVE } from "./host.js";
import { DREAMER_GUIDES } from "./spaces.js";

// ---- the frame -------------------------------------------------------------------------------------------------
// The pages, in the window's order. space: a space's own settings have it too ("local": only a space on this computer);
// the others are one setting for every space (docs/settings.md says which and why).
export const SECTIONS = [
  { id: "agents", title: "Agents", icon: "bot", space: true },
  { id: "tasks", title: "Tasks", icon: "list-checks", space: true },
  { id: "secrets", title: "Secrets", icon: "key", space: true },
  { id: "machines", title: "Machines", icon: "network" },
  { id: "web", title: "Web", icon: "globe" },
];
// The window's title over its pages: Everywhere's, or a space's own.
export const TITLE = "Settings";
export const SPACE_TITLE = "Space settings";
export const EVERYWHERE = "Everywhere";
export const THIS_COMPUTER = "This computer";
export const LOCAL = "local";
export const machineLabel = (key) => (key === LOCAL || key == null ? THIS_COMPUTER : key);
// A space's own settings, at their top: which space, and on which machine.
export const onlyFor = (space, machine) => `Only for ${space} on ${machine}`;

// ---- the level switch ------------------------------------------------------------------------------------------
// At the top of each page a space can set its own of: what the page sets, Everywhere's or one space's, and a picker
// to change it (Everywhere, then every space, by machine). A page that is one for every space says so instead.
export const LEVEL = {
  label: "Applies to",
  everywhere: "Every space, unless it sets its own.",
  space: (machine) => `Only this space, on ${machine}. What it doesn't set is inherited from Everywhere.`,
  find: "Find a space…",
  spaces: "Spaces",
  none: "No space matches.",
  global: "The same for every space.",
};

// ---- under a row -----------------------------------------------------------------------------------------------
// In a space: "Set for this space · Reset" or "Inherited from Everywhere"; on Everywhere, the spaces that set their
// own. On a machine's own rows (Machines): "Set for this machine · Reset" or "Inherited from all machines".
export const CHANGED_HERE = "Set for this space";
export const SET_FOR_MACHINE = "Set for this machine";
export const RESET = "Reset";
export const RESET_TIP = (from) => `Back to ${from}'s`;
// where an inherited value comes from: Everywhere, or the machine a value set before still comes from
export const fromWord = (level, key) => (level === "machine" ? machineLabel(key) : EVERYWHERE);
export const inheritedFrom = (from) => `Inherited from ${from}`;
export const sameAs = (level, key) => inheritedFrom(fromWord(level, key));
export const spacesOwn = (n) => (n === 1 ? "1 space sets its own" : `${n} spaces set their own`);
export const machinesOwn = (n) => (n === 1 ? "1 machine uses its own" : `${n} machines use their own`);
export const SAME_AS_ALL_MACHINES = "Inherited from all machines";

// ---- Agents ----------------------------------------------------------------------------------------------------
export const ROLES = [
  { id: "coordinator", title: "Guide", about: "Plans the work and starts a task for each part.", file: "assistant.md",
    told: "What every Guide is told first" },
  { id: "worker", title: "Workers", about: "Do one task each.", file: "worker.md", told: "What every worker is told first" },
  { id: "reviewer", title: "Reviewer", about: "Checks each task's work before it's ready.", file: "reviewer.md",
    told: "What every reviewer is told first" },
];
export const EDIT_INSTRUCTIONS = "Edit instructions";
// The instructions editor (mods/coordinator's instructions view, over Settings): its note under the text, by role,
// and what it says once a change is in the file.
export const INSTRUCTIONS = {
  title: "Instructions", done: "Done", saved: "Saved.", notSaved: (why) => `Not saved: ${why}`,
  notes: {
    coordinator: "Every Guide uses this. Repo-specific rules go in the repo's AGENTS.md or CLAUDE.md. Changes apply when a Guide restarts.",
    worker: "Every worker gets this first. Repo-specific rules go in the repo's AGENTS.md or CLAUDE.md. Changes apply to the next task that starts.",
    reviewer: "Every reviewer gets this first. Repo-specific rules go in the repo's AGENTS.md or CLAUDE.md. Changes apply to the next review.",
  },
};
export const USE_OTHER_CLI = "Use other CLI";
export const LOADING_AGENTS = "Loading agents…";
// An unset Reviewer's button: what runs, the other CLI.
export const otherCliWords = (cli) => `Other CLI (${NAMES[cli] ?? cli})`;
export const otherCli = (worker) => (worker === "codex" ? "claude" : "codex");
// Reactions (ouroboros-task's reactions.py): every agent (Assistants, task workers, automation runs, agent tabs) reacts to
// some of your messages with an emoji; off, none does. Kept as agents.reactions; SHEP-42 kept it as assistant.reactions
// (upgradeReactions moves it).
export const REACTIONS = { title: "Reactions", about: "Agents react to some of your messages with an emoji, as a person would." };
// Suggested replies (SHEP-186): an agent ends its reply with one to three replies you would likely send next, shown as
// bubbles above the box: a tap sends one, a press held puts it in the box to edit. Off: no agent suggests, none show.
export const SUGGESTIONS = { title: "Suggested replies", about: "Your agents suggest up to three replies you'd likely send next, or one per option when they ask, as bubbles above the box: tap one to send it." };
// Agent budget (ouroboros-task's budget.py): a Guide's soft cap on its space's running task agents, weighed by model
// cost; over it, a start still happens and says so. Kept as agents.budget (units; 0 is off) and agents.weights.
export const BUDGET = {
  title: "Agent budget",
  about: "How many tasks a space's Guide runs at once, weighed by model: one unit is 20 Haiku, 7 Sonnet, 3 Opus or Sol, or 1 Fable or Astra. Past it a task still starts, and its Guide is told to queue the next instead.",
  families: ["haiku", "sonnet", "opus", "sol", "fable", "astra"],
  weightsTitle: "Budget weights",
  weightsAbout: "Units per model family, over Ouroboros's; a family:effort key wins for that effort. Empty: Ouroboros's.",
  weightsExample: '{"opus": 0.5, "fable:max": 2}',
  badWeights: "Write the weights as {\"haiku\": 0.05, \"fable:max\": 2}: a model family, maybe :effort, and units of 0 or more.",
};
export const budgetWord = (v) => (!Number(v) ? "Off" : `${Number(v)} unit${Number(v) === 1 ? "" : "s"}`);
// Codex permission (SHEP-565): the mode a Codex task, Assistant or helper starts in when nothing more specific picks
// one (a task's, a role's, a chat's own pick wins). Unset: Ouroboros's default, Auto. Kept as agents.codex_perm,
// Everywhere's only; ouroboros-task's settings.py codex_perm reads the same key.
export const CODEX_PERMS = [["auto", "Auto"], ["read-only", "Read only"], ["approve", "Approve for me"], ["full", "Full access"]];
export const CODEX_PERM = { title: "Codex permission", about: "What Codex starts in when you haven't picked a mode for that task, Guide or chat. Full access runs without asking or a sandbox." };
export function codexPermOf(file) {
  const v = file?.everywhere?.agents?.codex_perm;
  return CODEX_PERMS.some(([id]) => id === v) ? v : "auto";
}
// Settings › Machines (SHEP-565): what uses a machine's memory, by task; what a task kept running for you, with Stop;
// what Ouroboros stopped after its task finished (ouroboros-task's leftovers.py).
export const LEFTOVERS = { memory: "Memory by task", none: "Nothing of a task's running now.", stop: "Stop", kept: "Kept running for you",
  notRunning: "not running now", stopped: "Stopped after its task finished" };
// A settings file's layers (everywhere, machines, spaces) with SHEP-42's assistant.reactions moved to agents.reactions
// (a layer that has both keeps agents'), and Everywhere's star_prompt dropped (the one-time GitHub star card, SHEP-79,
// is gone: SHEP-225). Changes cfg in place and returns it.
export function upgradeReactions(cfg) {
  if (cfg?.everywhere && typeof cfg.everywhere === "object") delete cfg.everywhere.star_prompt;
  const layers = [cfg?.everywhere, ...Object.values(cfg?.machines ?? {}), ...Object.values(cfg?.spaces ?? {})];
  for (const l of layers) {
    const old = l && typeof l === "object" ? l.assistant : null;
    if (!old || typeof old !== "object" || !("reactions" in old)) continue;
    if (typeof old.reactions === "boolean" && typeof l.agents?.reactions !== "boolean") l.agents = { ...(l.agents ?? {}), reactions: old.reactions };
    delete old.reactions;
    if (!Object.keys(old).length) delete l.assistant;
  }
  return cfg;
}
// Feedback offers (ouroboros-task's feedback.py, SHEP-78): an agent that hits a problem in Ouroboros itself offers once to
// file it as a GitHub issue, filed only on your yes. Kept as agents.feedback (on unless turned off) and, Everywhere's
// only, agents.feedback_repo (the repo it files to; empty: Ouroboros's own).
export const FEEDBACK = {
  title: "Feedback offers",
  about: "When Ouroboros itself misbehaves, agents offer once to file it as a GitHub issue, only with your yes.",
  repoTitle: "Feedback repo",
  repoAbout: "Where feedback issues go, as owner/name. Empty: Ouroboros's own repo.",
  repo: "mscottnelson/ouroboros",
  bad: "Write it as owner/name, like mscottnelson/ouroboros.",
};
// Dreamers (dreams.py on): which of the Dreamers stream's Guides the scheduler starts, Everywhere's only, kept as
// dreamers.on by concern (DEFAULTS: the Gardener). The others stay defined but never start.
export const DREAMERS_ON = {
  title: "Dreamers",
  about: "Which dreamers start when they're due, by concern. The others never start. None: no dreams.",
  none: "None",
  bad: "Name dreamers by concern, like Gardener, Router.",
};
export const CONCERNS = DREAMER_GUIDES.map((g) => g.replace(/^dreamer-/, ""));
const cap = (c) => c[0].toUpperCase() + c.slice(1);
export const dreamerWords = (on) => (Array.isArray(on) && on.length ? CONCERNS.filter((c) => on.includes(c)).map(cap).join(", ") : DREAMERS_ON.none);
// the concerns typed ("Gardener, router"); [] for none; null when one isn't a dreamer
export function dreamersFrom(word) {
  const ws = String(word ?? "").split(/[\s,]+/).map((w) => w.toLowerCase()).filter((w) => w && w !== "none");
  return ws.every((w) => CONCERNS.includes(w)) ? CONCERNS.filter((c) => ws.includes(c)) : null;
}
// owner/name from what was typed (owner/name or a github.com link), "" for empty, null when it isn't one.
export function feedbackRepo(v) {
  const s = String(v ?? "").trim().replace(/^(?:https?:\/\/)?(?:www\.)?github\.com\//, "").replace(/\/+$/, "").replace(/\.git$/, "");
  if (!s) return "";
  return /^[A-Za-z0-9-]+\/[A-Za-z0-9._-]+$/.test(s) ? s : null;
}
export const BACKUP = { title: "Backup agent", about: "The other CLI takes over a task once when its agent can't go on." };
// The machines where the other CLI can't take over (ouroboros-task's check, ~/.local/state/ouroboros/cli-check.json's machines: this
// computer is ""), in one line. m: the scope's machine ("local" or its name), null for Everywhere (every machine).
export function backupProblem(checks, m, cli) {
  const here = Object.entries(checks ?? {}).filter(([k]) => m === null || k === (m === LOCAL ? "" : m));
  return here.filter(([, c]) => c?.[cli] === "missing" || c?.[cli] === "signed-out")
    .map(([k, c]) => `Can't on ${k || "this computer"}: ${NAMES[cli] ?? cli} is ${c[cli] === "missing" ? "not installed" : "signed out"}.`).join(" ");
}

// The model menu's words (mods/chat-models, settings mode) and its button's: "Opus 5.5 · 1M · High".
// the model list's headings come from core/agents.js modelSections (Pinned, Recent, Models)
export const MODEL_MENU = { reasoning: "Reasoning", fast: "Fast", ultrafast: "Ultrafast", permissions: "Permissions" };
const modelOf = (menus, sel) => menus?.[sel?.agent]?.models?.find((m) => m.id === sel.model) ?? null;
export function modelLabel(menus, sel) {
  const m = modelOf(menus, sel);
  const level = sel?.effort ?? m?.defaultEffort ?? null;
  return [m?.name ?? sel?.model, levelName(level), speedName(sel?.fast)].filter(Boolean).join(" · ") || "Choose a model";
}
// What the agents offer, from each CLI's own settings (agents.js parseDefaults) and which are installed:
// { menus, permDefault, defaults } (defaults: the first installed CLI's own, what an unset role runs).
// `codexPerm`: Settings' Codex permission (codexPermOf).
export function choicesFrom(dflts, installed = { claude: true, codex: true }, codexPerm = "auto") {
  const menus = Object.fromEntries(["claude", "codex"].filter((k) => installed[k]).map((k) => [k, menuFor(k, dflts[k])]));
  const permDefault = { claude: dflts.claude?.mode ?? "manual", codex: codexPerm };
  const first = menus.claude ? "claude" : Object.keys(menus)[0] ?? "claude";
  const c = current(first, [], {}, dflts[first]);
  const model = rowFor(first, c) ?? menus[first]?.models?.[0]?.id ?? null;
  return { menus, permDefault, defaults: { agent: first, model, effort: c.effort ?? null, fast: false, perm: permDefault[first] } };
}
// What a role's model button starts from: its own choice, else for the Reviewer the other CLI, else the defaults.
export function roleSel(role, own, choices, worker) {
  if (own) return { sel: { ...own }, unset: false };
  const o = otherCli(worker);
  if (role === "reviewer" && choices?.menus?.[o])
    return { sel: { agent: o, model: choices.menus[o].models[0]?.id ?? null, effort: null, fast: false, perm: choices.permDefault?.[o] ?? null }, unset: true };
  return { sel: choices?.defaults ? { ...choices.defaults } : null, unset: true };
}
// What an Assistant's chat starts on before its first message, as its model button says it (the window's chat
// loadChoice, the web's): the choice kept or set (`st`: { agent, model, effort, fast, perm }) when its agent is on
// offer there, else the defaults (the first installed CLI's own).
export function freshSel(st, choices) {
  return st?.agent && choices?.menus?.[st.agent] ? { perm: choices.permDefault?.[st.agent] ?? null, effort: null, fast: false, ...st } : { ...(choices?.defaults ?? {}) };
}
// A model picked in the menu: the effort and speed stay where it has them; another agent brings its own permission
// modes, the nearest to the one chosen (agents.js permAcross).
export function chooseModel(menus, permDefault, sel, agent, id) {
  const m = menus?.[agent]?.models?.find((x) => x.id === id);
  if (!m) return sel;
  const next = { ...sel, agent, model: id };
  if (next.effort && !m.efforts.includes(next.effort)) next.effort = null;
  next.fast = speedFor(m, next.fast);
  if (agent !== sel.agent) {
    next.perm = permAcross(sel.perm, agent, permDefault);
    next.fast = false;
  }
  return next;
}

// ---- Tasks -----------------------------------------------------------------------------------------------------
// One line under each row's title (by its key, section.field).
export const ABOUT = {
  "tasks.merge": "Who merges a task once it's Ready: you, by accepting it, or Ouroboros.",
  "tasks.review_rounds": "A task's agent has its work reviewed and fixes what's found.",
  "tasks.must_fix": "What the agent fixes before it says ready. It lists the rest.",
  "tasks.adversary": "After a round passes, one more reviewer attacks the change. Auto: a change to auth, secrets, sandboxing or hooks.",
  "tasks.proof": "Each task shows real proof of its work in one artifact, linked from Accept.",
  "tasks.archive_after": "Done tasks move to Archived, with their chat and summary.",
  "tasks.worktrees": "In a git repo, each task gets its own worktree and branch.",
  "tasks.lean_start": "Claude task agents start without your skills and MCP servers, with their tools named. An archetype can say its own.",
  "tasks.github": "Ready pushes its branch and opens a pull request. Off: nothing goes to GitHub, and Accept merges here.",
  "automations.enabled": "Tasks an agent set to start on a schedule or an event.",
};
// Each a box under its words, saved in tasks.<field>: the shell command run in each new worktree before its agent
// (tasks.setup, #1197: ouroboros-task runs it, a failure holds the task), then what a task's agent is told to do first
// and last (tasks.start_notes / finish_notes), and the command Herdr runs in the repo once a task is done
// (tasks.accept_command, #1102: ouroboros-task's after_accept.py). mono: a command, in monospace.
export const NOTES = [
  { id: "setup", field: "setup", mono: true, title: "Before the agent starts",
    about: "A shell command run in each new worktree first. If it fails, the agent doesn't start and the task says why.",
    example: "bun install" },
  { id: "start", field: "start_notes", title: "When a task starts", about: "Steps its agent does before the work.",
    example: "Install packages, copy .env from the main folder" },
  { id: "finish", field: "finish_notes", title: "When a task finishes", about: "Steps its agent does before it says the task is ready.",
    example: "Stop the dev server you started, delete temp files" },
  { id: "accept", field: "accept_command", mono: true, title: "When a task is accepted",
    about: "A command Ouroboros runs in the repo once it's done, to clean up what it made. $OUROBOROS_TASK_ID, $OUROBOROS_TASK_BRANCH and $OUROBOROS_TASK_WORKTREE say which task.",
    example: "dropdb --if-exists \"test_$OUROBOROS_TASK_ID\"" },
];
export const SAVED = "Saved";
// Base branch, a space's only (tasks.base): checked before it's saved.
export const BASE = {
  title: "Base branch",
  about: "New tasks branch from it and merge into it. Empty: the branch the folder has checked out.",
  empty: (now) => (now ? `Its branch now: ${now}` : "Its current branch"),
  missing: (want) => `There's no branch “${want}” here or on origin.`,
  follows: "the folder's branch",
};
// A branch name git could have (before asking git whether it is there).
export const branchShape = (b) => !/^-|[\s~^:?*[\\]|\.\.|@\{/.test(b);
// Branch names (tasks.branch, #570): a folder's new task branches, Everywhere's or a space's own; ouroboros-task fills
// it in (settings.py BRANCH_PATTERN, branch_pattern_problem). A task's own --branch wins.
export const BRANCH = {
  title: "Branch names",
  about: "New tasks' branches. {slug} is the task's title; a name already taken gets -2.",
  pattern: "task/{slug}",
};
// Worktrees folder (tasks.worktree_root): where new task worktrees go; ouroboros-task's launch.py reads it.
export const WORKTREE_ROOT = { title: "Worktrees folder", about: "Where new tasks' worktrees go.", example: "~/worktrees", empty: "Ouroboros's own folder" };
// Extra flags (tasks.claude_flags, tasks.codex_flags, #1222): a CLI's own launch flags for a space's task agents, such
// as --advisor opus. ouroboros-task checks them (`ouroboros-task flags`, flags.py: real flags only, none Ouroboros sets) and
// keeps them one word each (--advisor=opus); a task's own (--flags, --set flags=) replace them.
export const FLAGS = {
  rows: [["claude", "Claude Code flags"], ["codex", "Codex flags"]],
  about: (cli) => `Extra flags for ${cli} when it runs a task, as you'd type them. A task can set its own. Empty: the level above's; "none": no extra flags.`,
  example: { claude: "--advisor opus", codex: "--search" },
  none: "none",
};
// Flags as one line, quoted only where a shell needs it: ["--advisor=opus", "--name=a b"] -> --advisor=opus '--name=a b'.
export function flagWords(list) {
  return (Array.isArray(list) ? list : []).map((w) => (/^[\w@%+=:,./-]+$/.test(String(w)) ? String(w) : `'${String(w).replace(/'/g, `'"'"'`)}'`)).join(" ");
}
// Why a Branch names pattern can't be used, or "" (ouroboros-task's branch_pattern_problem says the same).
export function branchPattern(pattern) {
  const p = String(pattern ?? "").trim();
  if (!p) return "";
  if (!p.includes("{slug}") && !p.includes("{n}") && !p.includes("{key}")) return "Put {slug} in it (the task's title), so each task's branch is its own.";
  if (/\{(?!(?:n|key|slug)\})[^}]*\}/.test(p)) return "Only {n}, {key} and {slug} can be filled in.";
  const sample = p.replaceAll("{n}", "4").replaceAll("{key}", "ABC-4").replaceAll("{slug}", "fix-login");
  if (/^[-/]|[/.]$|\.lock$|[\s~^:?*[\\]|\.\.|@\{|\/\/|\/\./.test(sample)) return "That isn't a name git allows for a branch.";
  return "";
}

// ---- Secrets ---------------------------------------------------------------------------------------------------
export const SECRETS = {
  about: "Agents use these by name and never see them.",
  asked: "Asked for", add: "Add", kept: "Kept", name: "Name", value: "Value", for: "For",
  namePlaceholder: "GITHUB_TOKEN", valuePlaceholder: "Paste the value",
  hint: "The same name again replaces it there.",
  save: "Save", saving: "Saving…", loading: "Loading…",
  none: "None. An agent that needs one asks in its chat.",
  give: "Give it", replace: "Replace", remove: "Remove", keep: "Keep",
  machine: "Machine", space: "Space",
  badName: "Name it like an environment variable: letters, digits and _, such as GITHUB_TOKEN.",
  noValue: "Paste the value first.",
  asks: (who, name) => `${who} asks for ${name}`,
  keptNote: (name, where) => `Kept ${name} for ${where}.`,
  removedNote: (name, where) => `Removed ${name} from ${where}.`,
  pasteNew: (name) => `Paste the new value for ${name}.`,
  // Kept on: the machine whose vault every machine's agents and voice calls use (ouroboros secrets move-to)
  keptOn: "Kept on", keptHere: "This computer", thisOne: "this computer",
  keptAbout: "Every machine's agents and voice calls get them from there. Pick an always-on machine.",
  // nobody picked one: they follow Serve from (core/secrets.js followTo)
  sameAsServe: (name) => `Same as Serve from: ${name}`,
  sameAbout: "They stay with the machine serving the web app, and move with it. Every machine's agents and voice calls get them from there. Pick another machine to keep them there instead.",
  forNow: (name) => `${name}, for now`,
  following: (to) => `They follow Serve from: they move to ${to} on their own, with a backup, once both machines are on.`,
  unreachable: (name) => `Can't reach ${name}, which keeps them: agents on other machines can't get secrets until it's back.`,
  notLinked: "A machine not linked from here keeps them.",
  moveConfirm: (name) => `Keep secrets on ${name}?`,
  moveDetail: (name, from) => `Every secret is copied to ${name}, checked, and then used from there by every machine. ${from} keeps a backup copy; moving them back brings back what was added since.`,
  moveVerb: "Move them",
  moving: (name) => `Moving them to ${name}…`,
  offline: "offline",
};
// A scope in words, for the list and the For picker: "Everywhere", a machine's name, "Space web".
export const secretWhere = (scope, machine, spaceName) =>
  scope === "space" ? `Space ${spaceName}` : scope === "machine" ? machine || THIS_COMPUTER : EVERYWHERE;

// ---- Machines --------------------------------------------------------------------------------------------------
export const MACHINES = {
  heading: "When new tasks wait, on every machine",
  limits: [
    { field: "start_memory", title: "Memory busy above", about: "New tasks there wait while more memory is in use." },
    { field: "start_load", title: "CPU busy above", about: "The 1-minute load, as a share of all its cores." },
    { field: "start_disk", title: "Disk busy above", about: "Its home or /tmp, whichever is fuller." },
  ],
  low: { title: "Workers run at low priority", about: "Task agents start below the Guide and your apps, and are ended first when memory runs out." },
  main: { title: "Install main as it lands", about: "When main moves in the checkout Ouroboros was installed from, this machine installs it once its checks pass, without stopping anything. On by default for an install from a checkout." },
  cap: { title: "Memory cap per worker", about: "A worker over it is slowed down, not ended. Applies to tasks started after a change." },
  own: { title: "Limits", about: "Same as all machines.", button: "Set its own" },
  old: { title: "Set before for its spaces", about: (names) => `${names.join(", ")}. These still apply to its spaces unless a space sets its own.` },
  home: { title: "Home Guide", make: "Make home space" },
  // core/newspace.js START_DEFAULT: New space and a home space's terminals (Okeanos's and Home's stay at ~ themselves)
  start: { title: "New spaces start in", group: "Where new spaces start, on every machine", placeholder: "~/Code",
    about: "New spaces, and Okeanos's and Home's terminals. Empty: ~/Code when it's there, else ~/dev, else ~.",
    notPath: "Give a folder from ~ or /, like ~/Code." },
};
// What the old machine scope could hold, as the person knows it.
export const OLD_NAMES = { coordinator: "Guide", worker: "Workers", reviewer: "Reviewer", backup: "Backup agent",
  automations: "Run automations", merge: "Merge", review_rounds: "Review", must_fix: "Must fix", adversary: "Adversary", proof: "Proof",
  archive_after: "Archive Done after", worktrees: "Worktrees", github: "Publish to GitHub",
  setup: "Before the agent starts", start_notes: "When a task starts", finish_notes: "When a task finishes", accept_command: "When a task is accepted", base: "Base branch", branch: "Branch names", agents: "Reactions" };
// Home Assistant's line: on or off, and what ouroboros-task's home round last found there (~/.local/share/ouroboros/tasks/.home.json).
export function homeAbout(on, st) {
  return !on ? "Off: nobody watches its disk, load and processes."
    : st?.assistant ? "Its home space's Guide watches its disk, load and processes."
    : st?.space ? "Its home Guide starts when you first write to it."
    : st?.error ? "Couldn't read it now. Trying again every minute."
    : "No home space there.";
}

// ---- Web -------------------------------------------------------------------------------------------------------
export const WEB = { title: "Ouroboros on the web", link: "Link", copy: "Copy", copied: "Copied", phone: "Open it on your phone",
  ignore: { title: "Trusted service accounts", none: "None",
    about: "macOS accounts the web app lets through on this Mac. Changed only in the settings file (web.ignore_accounts)." },
  links: { title: "Reference links", none: "None",
    about: "How the chat links short references, in GitHub's autolink forms: shop#12 and shop@a1b2c3d by a default owner or a repo's full name, TICK-12 by a key prefix and its URL. Changed only in the settings file (web.links)." } };
// The Web page's state line: not read yet, no service, or what the service last said (web.json).
// Served from another machine (Serve from, core/host.js): says which; a move under way says that first.
export const webState = (loaded, w) => (!loaded ? "Reading…"
  : !w ? "Ouroboros's service isn't running here." : w.serve?.moving ? SERVE.moving(w.serve.moving)
  : w.serve?.host && !w.serve.reachable ? SERVE.unreachable(w.serve.host) : w.why ? w.why
  : w.serve?.host ? SERVE.elsewhere(w.serve.host) : "On, private to your tailnet.");

// ---- the rows' choices -----------------------------------------------------------------------------------------
export const MERGE = [["ask", "On Accept"], ["checks", "After all checks pass"], ["auto", "Right away"]];
export const MUST_FIX = [["blocker", "Blockers"], ["major", "Major and up"], ["minor", "Everything"]];
export const ADVERSARY = [["auto", "Auto"], ["on", "On"], ["off", "Off"]];
export const ROUNDS = [[0, "Off"], [1, "1 round"], [2, "2 rounds"], [3, "3 rounds"]];
export const ARCHIVE = [[0, "Off"], [1, "1 day"], [3, "3 days"], [7, "1 week"], [30, "1 month"]];
export const ONOFF = [[true, "On"], [false, "Off"]];

export const DEFAULTS = { tasks: { merge: "ask", review_rounds: 0, must_fix: "major", adversary: "auto", worktrees: true, github: true, archive_after: 7, proof: true, lean_start: false }, automations: { enabled: true },
  agents: { reactions: true, suggestions: true, feedback: true, feedback_repo: "", codex_perm: "", budget: 1 }, dreamers: { on: ["gardener"] } };

// [section, field, label, choices | { min, max }]
export const TASK_ROWS = [
  ["tasks", "merge", "Merge", MERGE],
  ["tasks", "review_rounds", "Review", ROUNDS],
  ["tasks", "must_fix", "Must fix", MUST_FIX],
  ["tasks", "adversary", "Adversary", ADVERSARY],
  ["tasks", "proof", "Proof", ONOFF],
  ["tasks", "archive_after", "Archive Done after", ARCHIVE],
  ["tasks", "worktrees", "Worktrees", ONOFF],
  ["tasks", "github", "Publish to GitHub", ONOFF],
  ["tasks", "lean_start", "Lean start", ONOFF],
  ["automations", "enabled", "Run automations", ONOFF],
];

// ---- the file, one to one with Settings ------------------------------------------------------------------------
// Every setting the file holds, by its path in a layer (everywhere, a space's, a repo's, a machine's), and where Settings
// shows it: the key of service/settings.ts's row (the web app draws the rows it has no control of its own for), or
// "web:<control>" for one of the web app's own. service/settings-keys.test.ts fails on a key one side lacks.
export const FILE_KEYS = {
  coordinator: "role.coordinator", worker: "role.worker", reviewer: "role.reviewer", "reviewer.agents": "web:reviewBoth",
  "guide.archetype": "guide.archetype", "backup.agent": "backup.agent",
  ...Object.fromEntries(["reactions", "suggestions", "feedback", "feedback_repo", "budget", "weights", "codex_perm"].map((f) => [`agents.${f}`, `agents.${f}`])),
  ...Object.fromEntries(["merge", "review_rounds", "must_fix", "adversary", "proof", "archive_after", "worktrees", "worktree_root", "github", "lean_start", "base", "branch",
    "claude_flags", "codex_flags", "setup", "start_notes", "finish_notes", "accept_command"].map((f) => [`tasks.${f}`, `tasks.${f}`])),
  "automations.enabled": "automations.enabled",
  ...Object.fromEntries(["start_memory", "start_load", "start_disk", "low_priority", "worker_memory", "start_folder", "update_from_main"].map((f) => [`machine.${f}`, `machine.${f}`])),
  home: "machine.home", "web.ignore_accounts": "web.ignore_accounts", "web.links": "web.links", "dreamers.on": "dreamers.on",
  plugins_off: "web:plugins", plugins_on: "web:plugins", shortcuts: "web:shortcuts", shortcut_letters_off: "web:shortcuts", analytics_off: "web:analytics",
};
// Each row's tooltip, by its FILE_KEYS row key (and the web app's device rows): what it changes, its default, when it
// matters. The web app shows it beside the row's name; `bun bin/settings-help` writes it into docs/settings.md.
const dflt = (about, d) => `${about.replace(/\.?$/, ".")} Default: ${d}.`;
const LIMIT = Object.fromEntries(MACHINES.limits.map((l) => [l.field, l.about]));
export const HELP = {
  "role.coordinator": "What a space's Guide runs on: agent, model, effort, speed and permissions. It plans the work and starts a task for each part.",
  "role.worker": "What tasks run on. Each task's agent does that one task; a task can pick its own.",
  "role.reviewer": "What checks a task's work when Review is on. Default: the other CLI than the task's.",
  "web:reviewBoth": dflt("With Review on, Claude Code and Codex each check every task, instead of one of them", "off"),
  "guide.archetype": "Who this space's Guide starts as: its standing instructions. Applies at the Guide's next start.",
  "backup.agent": dflt(BACKUP.about, "on"),
  "agents.reactions": dflt(REACTIONS.about, "on"),
  "agents.suggestions": dflt(SUGGESTIONS.about, "on"),
  "agents.feedback": dflt(FEEDBACK.about, "on"),
  "agents.feedback_repo": FEEDBACK.repoAbout,
  "agents.budget": dflt(BUDGET.about, "1 unit; Off has no budget"),
  "dreamers.on": dflt(DREAMERS_ON.about, "Gardener"),
  "agents.weights": BUDGET.weightsAbout,
  "agents.codex_perm": dflt(`${CODEX_PERM.about} Read only changes nothing; Auto works in the folder and asks for more; Approve lets Codex's own review answer instead of you.`, "Auto"),
  "tasks.merge": dflt("When a task's work merges. When I mark it as done: only when you mark it as done. When all checks pass: once it's ready and all its checks pass. Right away: as soon as it's ready", "When I mark it as done"),
  "tasks.review_rounds": dflt("Before a task is Ready for review, a second agent checks its work and the task's agent fixes what it finds", "off"),
  "tasks.must_fix": dflt(ABOUT["tasks.must_fix"], "Major and up"),
  "tasks.adversary": dflt(`${ABOUT["tasks.adversary"]} A task's --set review.adversary wins`, "Auto"),
  "tasks.proof": dflt("Each task shows real proof of its work on one page, linked from where you mark it as done", "on"),
  "tasks.archive_after": dflt(ABOUT["tasks.archive_after"], "1 week; Off keeps them in Done"),
  "tasks.worktrees": dflt(`${ABOUT["tasks.worktrees"]} Off: tasks work in the folder itself.`, "on"),
  "tasks.worktree_root": `${WORKTREE_ROOT.about} Empty: ${WORKTREE_ROOT.empty}.`,
  "tasks.github": dflt("A ready task pushes its branch and opens a pull request. Off: nothing goes to GitHub, and marking it as done merges it here", "on"),
  "tasks.lean_start": dflt(`${ABOUT["tasks.lean_start"]} Starts lighter, for tasks that don't need them.`, "off"),
  "tasks.base": BASE.about,
  "tasks.branch": dflt(BRANCH.about, BRANCH.pattern),
  "tasks.claude_flags": FLAGS.about("Claude Code"),
  "tasks.codex_flags": FLAGS.about("Codex"),
  ...Object.fromEntries(NOTES.map((n) => [`tasks.${n.field}`, `${n.about} Empty: nothing.`])),
  "automations.enabled": dflt(`${ABOUT["automations.enabled"]} Off: none start.`, "on"),
  "machine.start_memory": dflt(LIMIT.start_memory, "80%"),
  "machine.start_load": dflt(`New tasks there wait while it's busier. ${LIMIT.start_load}`, "100%"),
  "machine.start_disk": dflt(`New tasks there wait while the disk is fuller. ${LIMIT.start_disk}`, "90%"),
  "machine.low_priority": dflt(MACHINES.low.about, "on"),
  "machine.worker_memory": dflt(MACHINES.cap.about, "off"),
  "machine.start_folder": MACHINES.start.about,
  "machine.update_from_main": MACHINES.main.about,
  "machine.home": dflt("Each machine's Home Guide watches its disk, load and processes", "on for this computer, off for the others"),
  "web.ignore_accounts": WEB.ignore.about,
  "web.links": WEB.links.about,
  "web:plugins": "Every feature is a plugin. Turn off what you don't use: it leaves the app until you turn it back on.",
  "web:shortcuts": dflt("Single letters work as shortcuts while you aren't typing in a box. Off: only shortcuts with a modifier key", "on"),
  "web:analytics": dflt("Ouroboros records how you use it, kept only on your machines: see, export or delete it here", "on"),
  // this device's own, kept in the browser
  "device.theme": dflt("The app's colours. System follows your device's light or dark mode", "System"),
  "device.width": dflt("How wide a chat's messages and its message box run on a wide screen", "Narrow"),
  "device.motion": dflt("Reduced keeps the app's animations to a minimum. System follows your device's setting", "System"),
  "device.sides": "Which side the chat sits on when a pane is open beside it, for this layout on this device.",
  "device.awake": dflt("Keeps this device's screen from sleeping while the app is open", "off"),
  "device.alerts": dflt("What this browser alerts you about: Needs me, Everything or Off. Needs me is an agent waiting on you or a task ready; the second adds tasks done", "Needs me"),
};
// HELP as docs/settings.md's table (between its settings-help markers)
export const helpTable = () => `| Setting | What it does |\n|---|---|\n${Object.entries(HELP).map(([k, v]) => `| \`${k}\` | ${v.replace(/\|/g, "\\|")} |`).join("\n")}\n`;
// The service's rows the web app draws with controls of its own (web/src/settings.tsx); it draws every other row as
// the service gives it (ServiceRows), so nothing in FILE_KEYS goes unshown.
export const WEB_OWN = ["role.coordinator", "role.worker", "role.reviewer", "agents.codex_perm", "guide.archetype", "tasks.merge", "tasks.proof",
  "tasks.review_rounds", "machine.start_folder", "machine.start_memory@", "machine.start_load@", "machine.start_disk@"];
// a row the web app draws itself: by its key, or for every machine's own (a key ending in "@")
export const webOwn = (key) => WEB_OWN.some((k) => (k.endsWith("@") ? key.startsWith(k) : key === k));
// What a file holds that isn't a setting: which machine or space a layer is, and what Ouroboros notes for itself.
// Read nowhere any more, ignored where a file still has them: LEGACY_KEYS.
export const FILE_STATE = ["version", "pushed_from", "here", "folder", "name", "machine", "analytics_noted", "adopt_offered"];
export const LEGACY_KEYS = ["autopilot", "tasks.max_running", "star_prompt", "assistant.reactions", "instructions", "off", "notify"];

// A row's value now, Everywhere's (the file's "everywhere" layer, else the default).
export function valueOf(file, section, field) {
  const v = file?.everywhere?.[section]?.[field];
  return v ?? DEFAULTS[section]?.[field] ?? null;
}

// The file with one Everywhere value changed (null: back to the default).
export function withValue(file, section, field, value) {
  const f = JSON.parse(JSON.stringify(file ?? {}));
  f.everywhere ??= {};
  f.everywhere[section] ??= {};
  if (value === null) delete f.everywhere[section][field]; else f.everywhere[section][field] = value;
  return f;
}

// A choice's words for its value, and back.
export const wordFor = (choices, v) => (Array.isArray(choices) ? choices.find(([x]) => x === v)?.[1] ?? String(v) : String(v));
export const valueFor = (choices, word) => (Array.isArray(choices) ? choices.find(([, w]) => w === word)?.[0] : Number(word));
