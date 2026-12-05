# ouroboros: a team that measures itself

Ouroboros runs coding agents as a team: archetypes in place of fixed roles, arranged into streams, with context
arriving when it is needed, and a permanent group that watches how well it all works and changes it. This page is the
design. Nothing on it is built until "Build units" says so.

## Names

| Old name or id | Ouroboros | What it is |
|---|---|---|
| Everything | **Okeanos** (oke) | The root Guide: every stream, space and machine, from one chat |
| a space's Assistant | **Guide** | A long-lived team member of a stream or space |
| a sidebar group (`sections`) | **Stream** | A named group of spaces by what they are tasked with; streams nest |
| (none) | **Dreamers** | The permanent stream that arranges the others and dreams |
| `assistant.md`, `worker.md`, `reviewer.md` | **archetypes** | Personas that start generic and specialise |

Okeanos is the world-encircling river, often drawn as a serpent biting its tail, that every stream rises from and
returns to. Its old name, Yggdrasil, still reaches it: as a space's stored Guide archetype, in a chat or by voice.

Ouroboros's name is on everything it installs: commands, env variables, labels, the herdr-core session, folders,
the service and its port (7790), so a Shepherdr install can stay installed beside it. Some internal ids (`coordinator`,
settings keys) keep their Shepherdr names, which people's settings hang on. The two never run at once (stop one before
starting the other), so they share herdr-core's one templates folder, where both name the role files `assistant`,
`worker` and `reviewer`.

## Shape

```
Okeanos
├── Dreamers            permanent
├── stream: billing
│   ├── stream: billing/ledgers
│   │   └── space: ledger-api
│   └── space: invoices
└── stream: home
    └── space: dotfiles
```

- **Guides** are long-lived. A Guide holds its stream's intent, writes the tasking prompts, picks each worker's
  archetype and the helpers it needs, decides, integrates, runs the full gate once, and keeps the stream's memory.
  It does not do the work itself. A stream has a lead Guide and may keep more for standing concerns (Dreamers keeps
  six); a space has one.
- **Workers** live for one task. **Helpers** (reviewer, researcher, verifier, adversary) live for one report.
- These are kinds of concern, not rungs. A worker that does well keeps being called on to work as it worked; it is
  never made a Guide, as an engine is never put behind the wheel. A Guide that sits idle or does badly is a prompt to
  reassess, which is the Dreamers' job, not a demotion.

## Archetypes

```markdown
---
name: schema-reviewer
extends: reviewer          # body and settings come from here first
kind: helper               # guide | worker | helper
scope: { paths: ["db/**", "migrations/**"] }
pick-when: a change touches the schema, a migration or a query plan
status: draft              # draft until a Guide has used it; then active
---
Identity, concerns and mode in a few lines. What this level adds to its parent, nothing more.
```

- A chain composes from the most generic up: `reviewer` → `schema-reviewer` → `ledger-schema-reviewer`. The body is
  the parents' bodies then its own; settings merge, the child's win.
- The bases are the role instructions, so Settings still edits them: `guide` (`assistant.md`), `worker` and
  `reviewer`. Shipped archetypes (`archetypes/` here: `lead`, `okeanos`, `dreamer`, `helper`, `writer`) build on them and are
  overridden by name from `~/.config/ouroboros/archetypes/`. ouroboros-task carries the shipped ones inside its one
  file, so every machine that runs tasks has them; nothing is copied into the person's folder, so an update never
  meets an edit there.
- A Guide starts as its space's `guide.archetype` setting (`spaces` → its id in the settings file; a space's
  Settings › Agents picks it from the guide-kind archetypes, from the Guide's next start), Okeanos's as
  `okeanos` when it names none, any other as plain `assistant.md`. Guides are still known by the
  `ouroboros.role=coordinator` label.
- A task's archetype may favour an agent, model and effort (`agent: codex`, `model: gpt-6-astra`,
  `effort: medium`). The task starts on them unless its own `--agent`, `--model` or `--effort` say otherwise;
  Settings' worker pick comes last. Its model and effort go only to the CLI its `agent:` names, and a Guide's are
  ignored (it starts on Settings' Guide pick), as are a reviewer's reached through `pairs:`. `ouroboros-task archetypes show` prints them. A favoured CLI that
  isn't installed or signed in on the machine gives way to Settings' worker pick, and the task's Agent line and card
  say so. `writer` favours Astra for work whose main reader is a person, and asks for its facts to be checked.
- `start: lean` starts a task's Claude worker without the person's skills and MCP servers and with its tools named
  (`launch.py` LEAN_CLAUDE, documented flags only); `start: default` keeps the default whatever Settings' Lean start
  says. `helper` and its children start lean. No task agent has the question dialog: it asks in its chat and Status line.
- A version is the composed chain's content hash; every task records `name@hash`.
- **On the fly:** a Guide that finds no archetype fitting a task writes one, extending the closest, as `draft`.
- **Winners are left alone.** An archetype that scores well is never rewritten. One not picked within its scope for a
  while, or scoring below its parent, is queued for the Dreamers' reassessment: rewrite, split, fold into its parent,
  or delete. A rewrite runs as a variant beside the current version on a share of picks until the scores separate.

## The loop

Every piece of work runs as a loop: gather context, act, check against ground truth, decide, until an exit test
passes, a budget runs out, progress stalls or input is needed. Ground truth is outside the model: a command's output, a
test result, a file, a verdict from an agent that didn't write the change. The shape is agentic-dev-configs' (its
`Claude/CLAUDE.md` B4, `agents/orchestrator.md`), with its orchestrator's outer loop split between a Guide and the
person's cards, and its workers' inner loop run by a task's agent.

```
intake -> orient -> plan -> build -> verify -> ship -> report
 Guide     Guide     Guide   task     task      person  task, then Guide
```

| Phase | Owner | In Ouroboros today | New |
|---|---|---|---|
| Intake | Guide | a chat message, a schedule or a task's news; not a change: answer it | — |
| Orient | Guide, with researcher helpers | stream and space memory, `ouroboros-task list`, the repo's docs and real gates | a `researcher` helper archetype |
| Plan | Guide | tasks with disjoint scopes (`ouroboros-task add`), each with an archetype, agent and model; order by `--after` | each task's exit test (`--exit`); the plan record; the one question batch |
| Build | task's agent | a worker in its worktree; red, green, check; the stall rule | — |
| Verify | task's agent, with helpers | Review on/off, rounds and Must fix; `ouroboros-task verify` starts one reviewer per Reviewer line and a `verifier` helper, then the `adversary` after a pass; `ouroboros-task reviewed --pass\|--fail` | — |
| Ship | person | `ready`, the Accept card, Merge as its setting says | — |
| Report | task's agent, then Guide | `ready`'s summary and details; the Status line | the Guide's plan report |

**The loop contract.** Every loop, a plan's or a task's, has:

- **Goal:** one sentence: the task's title and the first line of its prompt.
- **Exit test:** the observable condition that means done. New: a task's `--exit "<test>"`, shown in its brief and on
  its card; a Guide writes one for every task it plans. Without one, `ready` asks for the evidence that the goal is met.
- **Evidence:** what each pass checks: command output, the verifier's report, the Proof artifact. `ready --details`
  names the commands and results; a claim without one doesn't count.
- **Budget:** fix rounds (3, the stall rule), Review rounds (the task's setting), and the Guide's cost units
  (`agents.budget`). Today `ready` enforces Review rounds, the cost budget only warns, and fix rounds are asked of the
  agent and read back from its Status line's passes.
- **Stall rule:** the same check failing the same way after two different fixes, or still failing after 3 fix rounds,
  or a pass that adds no new evidence: stop, report `partial`. A check that changes result with no change is flaky: run
  it once more, then report it as flaky; a flaky pass is no pass.
- **Exit state:** the report's `Status:` line (Harnesses, below), which Stop reads into the context log. `done` moves
  nothing: Ready still comes only from `ready`. A worker's `partial` and `blocked` set Needs you, `why` from the
  reason, until its next report or the person's reply; `needs-input` sends the question above the line to its
  Guide's space.

**The one question batch.** After Orient, a Guide asks the person once, in one question card: every question whose
answer changes the plan, every permission the plan will need through its end (merge, push, anything outward-facing),
and each fork it expects mid-build with the option it will take. An unanswered question takes its proposed default; an
unanswered permission is not granted. After the batch:

- A worker's `needs-input` goes to its Guide, never straight to the person.
- A Guide decides a gap itself when a safe option exists (reversible, inside the approved scope, no contract or
  security change) and logs it on the plan as `self`.
- Otherwise it parks the affected tasks, finishes the rest, and puts the question in its report with options and a
  recommendation. A permission the batch didn't grant is never taken.
- A committed secret is never parked: the worker raises it at once with `ouroboros-task alert` and pushes nothing.

**The plan record** is the outer loop's ledger, kept in the knowledge graph (below): a plan id over its tasks, holding the batch's answers (`me`), the
Guide's own decisions (`self`, with why) and what is parked. Task state (status, branch, review rounds, PR) already
lives in `ouroboros-task` and isn't copied. After a restart or compaction a Guide rebuilds from
`ouroboros-task plan show <id>` plus `git log`, never from memory; SessionStart names its open plans and nothing more.
The ledger under Measuring is the other one: one row per finished task, for scoring.

**Verify, then attack.** A round is the Reviewer lines' reviewers plus one `verifier`, all fresh and read-only, started
together by `ouroboros-task verify`, which then says how to wait for, read and record the round. The verifier runs the
repo's real gates and reports raw pass or fail; it never invents a command. Once a round finds nothing at or above Must
fix, an `adversary` attacks the change for security holes and exploit paths (throwaway proofs outside the repo only),
fresh each pass, when the task's `review.adversary` setting is on (`--set review.adversary=on|off`, else Settings'
`tasks.adversary`; default: on for a change whose paths name auth, secrets, sandboxing or hooks). Its rounds count against the same Review rounds: unlike agentic-dev-configs,
which attacks every change on a budget of its own, the person sets one number for a task and a docs change isn't
attacked. Findings come back as fixes. `reviewed` records `--pass` or `--fail`; while rounds are left, `ready` takes
only a commit a round passed on, and the adversary's pass too when it is on.

**Side fixes.** An unrelated problem found mid-task never rides along. The worker runs `ouroboros-task side <its key> "<title>"
--why "<what and where>"`, which adds a todo task in the same space linked to its own (listed on its card's details),
and carries on; the Guide decides when it starts. One that is a hard prerequisite makes the worker report `blocked`, naming it. A pre-existing security
hole in a public repo gets no pull request or public issue: it goes to the person.

## The knowledge graph: a provider contract

The graph is the foundation: the loop itself and everything it remembers live behind one interface, so any store
can hold it, and every later unit (the loop DAG minimap, the plan record, memory, scorecards, dreams) reads and writes
through it rather than keeping a store of its own. Ouroboros defines the contract and ships a plain default; a person
plugs in their own provider from their own settings. No provider is named in this repo.

**What it stores:** nodes with an id, a kind, a scope (`loop`, stream, space, sidecar) and a few fields, and typed
edges between them. The loop's kinds, in scope `loop`, each with its live `state` and `machine`: `okeanos`, `stream`,
`space`, `guide`, `task` (a mirror; the task list stays the truth), `agent`, `subagent`. What it remembers: `plan`,
`decision` (`me` or `self`, with why; settled or open), `question` (open, answered or parked, with its options),
`memory` (pinned or not), `evidence` (a commit, a command's result, a journal entry). Edges: `oversees` (Okeanos →
stream → Guide → task → side task, agent → subagent), `in-space`, `in-stream`, `after`, `in-plan`, `decides`, `answers`, `side-of`,
`supersedes`, `cites`.

**Who keeps the loop current:** `ouroboros-task graph sync` derives the loop's nodes from the task lists, the Guides
and this machine's terminals and puts them; a node it no longer finds stays, as state `gone`. The scheduler's pass
runs it (K2). A Guide carries its `stream` and `stream_name`: its space's in the sidebar's shared data, else its own
label's (a lead, a dreamer). A task `needs` while the news pass last saw it waiting on the person.

**What it answers.** Every operation is one JSON request and one JSON answer:

| Operation | For |
|---|---|
| `hello` | the contract version and which operations it serves; the default serves the rest |
| `put` | add or update nodes and edges, idempotent by id |
| `node(id)`, `nodes(scope?, kind?, state?)` | one node; nodes by kind or state (the minimap's running tasks) |
| `subtree(id, edge?)` | what a node oversees, all the way down, with the edges among them (the minimap) |
| `graph(scope)`, `changes(since?)` | a whole scope's nodes and the edges among them, with `at`; `at` moves on any write, so `changes` is the feed a page polls (the loop DAG minimap) |
| `open_questions(scope)` | a Guide's batch and its report |
| `decisions(scope, settled?)` | a Guide rebuilding a plan; a worker's brief naming what is already settled |
| `memory(scope, text, limit)` | UserPromptSubmit's memory match |
| `plan(id)` | `ouroboros-task plan show` |
| `related(id, edge?)` | side tasks, what a decision rests on |
| `compress(scope)` | the Gardener: duplicates, superseded and never-read entries, as proposals it never applies itself |

**How a provider plugs in:** the settings file's `graph`, shaped like the managed MCP set: `{ "command": …, "args": […],
"env": { "NAME": "${NAME}" } }`, a long-lived process speaking JSON lines on stdin and stdout; a sidecar may name its
own, and what is written in its scope goes only there. A provider serves at least `hello` and `put`; an operation its
`hello` leaves out goes to the default store, which then keeps its writes too. `ouroboros-task graph check` runs the
contract's tests against the configured provider: a fixture in scope `graph-check`, each answer against the default's.

**No provider:** the default is a file store in the data folder (JSON lines per scope) that serves every operation
plainly: memory by word match, `compress` by exact duplicates and `supersedes` edges. A provider that is down or
slow never holds up an agent: a hook waits at most 300 ms and then goes without, and writes queue locally and replay,
in order, on the next unhurried request (the scheduler's minute) that it answers. The contract, the adapter and the default are mechanism; what is stored is policy a dream may
change through the checker.

## Scope follows selection

What the person sees and what an agent is told come from one query: the graph's `subtree` of the selected node.
Okeanos's is everything, a stream's lead its stream's Guides' tasks, a Guide its own, a task itself and what it runs.

**The person's side** (the web app, `web/shared/scope.ts`):

- The Tasks pane holds the selected node's subtree: Okeanos every task, a stream its spaces', a Guide its own, a task
  itself and its side tasks. A breadcrumb over it (Okeanos › stream › Guide › task) widens a step; the minimap dims
  what is outside, and a node there narrows to it.
- Needs-you counts count only what is in scope. Nothing urgent hides: "+3 elsewhere" counts what needs the person
  outside it, and a tap widens to the smallest scope that holds them, the same climb escalation makes.
- Search, the filter's choices and @mentions start in the scope, with a one-tap Everywhere. The flat all-spaces list
  shows only under Okeanos; a stream's count in the sidebar is the sum of its spaces'. A one-space view is the Guide's
  case.
- The URL carries the scope (`?scope=stream:<id>`), so a reload, a phone or a shared link opens the same view.

**The agents' side** (`scope.py`):

- **SessionStart.** A Guide's start adds one line of its own tasks' counts and the titles that need the person (at
  most 300 characters); a stream's lead, its stream's; Okeanos one line across streams, those needing the person first,
  never a line a task (at most 400). A graph that doesn't answer in time leaves the line out.
- **News.** A task's news goes to its space's Guide only. What needs deciding (needs-you, failed, start-blocked, a
  failed accept command) climbs one level only when that Guide can't take it, none live for 2 minutes or stuck at its
  own start: to its stream's live lead, else Okeanos. A Guide stuck at its start is told the same way.
- **Okeanos's overview** of news its Guides already had is one summary line by stream (at most 400 characters), not a
  line a task. Over a fixture fleet of 40 tasks in three streams (`test/test_scope.py`): 716 characters before, 148
  after, plus a 174-character SessionStart line; a Guide's start grows by 102.

## Context, just in time, the same in every harness

A launch brief carries only the task, its exit test, the archetype's identity paragraph and the Settings block.
SessionStart carries only bearings: who the agent is, where, who it answers to, how it reports, and a line for each
switch that shapes every reply (reactions, suggested replies; a Guide's Settings block). Everything else
arrives through hooks at the moment it becomes relevant, and a command's own refusal (`ready` without a review round,
a guard's "not the live session") is the cheapest hook of all: the rule arrives exactly when it is broken.

- One dispatcher, `ouro-hook <event>`, passed on each launch (Claude Code `--settings`, Codex `-c` hook overrides),
  never written into `~/.claude` or `~/.codex`. The installer writes two hooks of its own there, unless `--no-hooks`:
  the question card's PermissionRequest hook (`ask-hook.sh`) and a SessionStart note (`session-note.sh`), in
  `~/.claude/settings.json` and `~/.codex/hooks.json`.

| Hook | Injects |
|---|---|
| SessionStart (`startup`, `resume`, `clear`, `compact`) | Bearings: space, stream, Guide, sidecar, archetype; a worker's or helper's report contract and stall rule; a helper's word on the agent-workflow files its task's work changed; after `compact`, the identity paragraph again |
| UserPromptSubmit | What Stop found; stream and sidecar memory that matches the message |
| PreToolUse on a path (read, edit, patch) | Context rules whose `paths:` match, once per session |
| PreToolUse on a command | Rules keyed to it (`gh pr create`, `hc`, a repo's tool) |
| PostToolUse after an edit | An agent-workflow file flagged for review |
| PostToolUse (any tool) | A worker's status nudge, once 5 minutes pass without a status |
| PostToolUse after a failure (Claude Code: PostToolUseFailure) | The known remedy for a matching error |
| Stop | The report-contract check and a sweep for agent-workflow changes; the task's outcome for the ledger. It adds nothing to the context; it blocks only for a Stop hold (execution policies, Dreamers) |
| PreCompact | What the summary keeps: the task, the pinned report contract word for word, the recent failures (each its command and `failed` or its exit code, never what the tool printed) |

- **Context rules** are small files: frontmatter `id`, `paths:` (globs from the repo root), `commands:` (a command's
  first words), `when:` (words in a message), `errors:` (words in a failed tool's output: a known remedy, its
  `commands:` narrowing which) or `replies:` (a check a Guide's own reply meets at Stop, such as `bare-reference`:
  given at its next prompt), then a few lines. **Precedence:** `user`, `sidecar`, `repo`, `stream`,
  `space`, `archetype`, then `shipped`. When two layers give a rule of one id, the first one's words go in and the
  text names the other: never one picked silently. Under the cap the last are left out first, and how many is said.
  The person's are in `~/.config/ouroboros/rules/` (a space's in `rules/spaces/<id>/`), a sidecar's in its `rules/`, a
  repo's are its `.claude/rules` with `paths:` (given to Codex; Claude Code reads them itself), an archetype's are the
  ones its `rules:` names (from `archetypes/rules/` beside the person's archetypes, then the shipped ones), and the
  shipped ones travel inside ouroboros-task. A stream's wait for streams. A repo's rules fire by path only. Rules are
  matched first and their ids settled among those that fire, so a rule that doesn't fire never silences another. A
  rule fires once per agent a session (a subagent has its own), and again after compaction.
- Every injection is logged by rule, layer and session in the context log (`context-log/` in the data folder: ids and
  numbers only, kept whether or not personal analytics is on), and a task agent's brief and every SessionStart answer
  by its size, so the Dreamers see which rules fire and whether firing goes with good outcomes. One that never fires, or never helps, is pruned.
- A worker's and a helper's start pins the report contract and the stall rule (Harnesses, below). Stop reads the
  Status line into the context log; a message without one counts as partial, and the agent hears so with its next
  prompt. Stop makes the agent go on only for a Stop hold, an execution policy (Dreamers, below).
- An agent-workflow file (`.claude/`, `CLAUDE.md`, `AGENTS.md`, `.codex/`, git hooks; in any case, since macOS's disk
  ignores it, or by a link to one; Ouroboros's rules and archetypes; the CLIs' instructions, settings, rules, skills
  and hooks in the home) that a worker or a helper changes, renames or deletes is flagged, never reverted: at once after
  an edit tool, and at Stop for what the turn's commands, commits and git's hooks changed (by mode and words, as git
  would commit them). The home is shared, so a change there is named as during the turn, not as the agent's, and
  what the tools write themselves (Claude Code's skill sync, the service's archetype sync) is left out where they write it. The sweep's
  git reads write nothing under `.git`. What was already changed when the
  session started counts only if it changes again. The agent is told, and its task's helpers hear of it at their
  start.
- Each hook's output stays well under the caps in [agents-and-terms](agents-and-terms.md): Claude Code 10,000
  characters, Codex about 2,500 tokens.
- A harness without the hook gets that context at launch instead; the harness table records which.

### Where each piece of guidance arrives

Most of the role files' words become shipped context rules (`commands:` and `when:` are built) and leave the start.
The per-harness reach of each event, and its fallback, is "Hooks by harness" below.

| Guidance | Today | Arrives by |
|---|---|---|
| Bearings, report contract, stall rule | the hook | SessionStart, every source |
| Identity paragraph again | the hook | SessionStart `compact` |
| After a restart: read your plan and news | `assistant.md` | SessionStart `resume`, `compact` (a Guide) |
| Reacting, suggested replies | session note, `worker.md` | SessionStart, one line each, only when the setting is on |
| Reading a reaction, a reply-to, a task or space mention | session note, both role files | UserPromptSubmit when the message holds that tag |
| Task news, GitHub news after `ready` | both role files | UserPromptSubmit when the message holds `<ouroboros-news>` (its event) or `<ouroboros-github>` |
| Stream and sidecar memory | the hook | UserPromptSubmit, matched to the message |
| What Stop found | the hook | UserPromptSubmit |
| Saying how it's going | `worker.md` | the closing line's status command; PreToolUse on `ouroboros-task status`; PostToolUse (any tool) once 5 minutes pass without a status |
| Starting workers, archetypes, flags | `assistant.md` | PreToolUse on `ouroboros-task add`, `start` |
| Schedules | `assistant.md` | PreToolUse on `ouroboros-task auto`; UserPromptSubmit on "remind", "every day" |
| Other machines | `assistant.md` | PreToolUse on `ouroboros-task machines`, `hc exec`; UserPromptSubmit on "my machines", "ssh"; `--on`'s own refusals |
| Secrets | both role files | PreToolUse on `ouroboros-secret`; UserPromptSubmit on "API key", "token", "password" |
| The person's own usage | `assistant.md` | PreToolUse on `ouroboros-task analytics`; UserPromptSubmit on "usage", "habits" |
| Browser and desktop | `worker.md` | PreToolUse on `ouroboros-browser`, `ouroboros-desktop` |
| Proof, checking a page, showing it in the chat | `worker.md` | PreToolUse on `ouroboros-artifact`; the Proof line |
| Review | `worker.md` | a clause of the closing line naming `ouroboros-task verify` (every brief, as Review can turn on later), which says the rest; `ready`'s refusal |
| Finishing: rebase, stop servers, one pull request, `--agents-md` | `worker.md`, closing line | PreToolUse on `ouroboros-task ready`, and its refusals |
| Feedback for Ouroboros | both role files | one SessionStart line; PreToolUse on `ouroboros-task feedback` |
| Never touch the live session | `worker.md` | the guard's refusal; PreToolUse on `hc server`, `kill`, `pkill`, `systemctl` |
| Editing a Herdr mod: one save, `herdr-app check` | `worker.md` | PreToolUse on a mod's path (`mods/*/*.js`, `mods/*/mod.json`) |
| A tool or folder's own rules | repo `.claude/rules`, the person's rules | PreToolUse by path or command (built) |
| The known remedy for an error | — | PostToolUse after a failure (built) |

### Budgets

Tokens are characters ÷ 4, measured on `main` at `2b642397` (file sizes; the brief and SessionStart from a live task's
own). A seed's budget is enforced by a test that fails when it is exceeded, never by prose: `test/test_repo.py`'s
SeedBudgets holds each seed over its budget to a ceiling in `test/seed-ceilings.json`, and GuidanceInventory holds
every row above to the rule or file `test/guidance-inventory.json` names.

| Seed | Today | Budget |
|---|---|---|
| A worker's SessionStart, all hooks (bearings and contract ≈ 950 characters; session note 2,655) | ≈ 900 | 250 |
| A Guide's SessionStart, without its Settings block | ≥ 660 (the session note alone) | 300 |
| A worker's brief without its task (`worker.md` 18,287 characters, closing line, Settings block) | ≈ 5,600 | 600 |
| A Guide's start (`assistant.md` 40,353 characters) | ≈ 10,100 | 1,500 |
| `reviewer.md` | ≈ 560 | 300 |
| The Settings block | ≈ 170 | 120 |
| An archetype's file, frontmatter included (`lead` 547; the others 164 to 222) | ≤ 550 | 200 |
| A context rule's file (the shipped two: 56, 73) | ≤ 75 | 150 |
| One hook answer | cap 500 (2,000 characters) | ≈ 300 typical, cap kept |
| A lean start's own flags (`launch.py` LEAN_CLAUDE: skills, MCP servers and tools cut by documented flags) | ≈ 25 | 30 |

## Sidecars: personal and work

A sidecar is a context overlay bound by scope, like a chezmoi base with a `.workrc` on top.

- **Scope:** path globs and git remote owners. `work` covers the employer's folders; `personal`, the one with no
  scope, the rest. A folder is in the first sidecar by name whose glob matches it, a parent or its repo's main
  checkout (so a task's worktree too, one its repo lists), or that owns one of its remotes (`host/owner` pins the
  host). A tool call is matched where it acts (its `cd` or `git -C` folder, its file's), not where the session began.
  An unreadable sidecar, or two with no scope, stops every sidecar's rules and identity, and the agent is told.
- **Holds:** context rules, a memory store, identity (git author, `gh` account), secret names (values stay in
  `ouroboros-secret` or the person's vault), and archetype overrides. Each is `sidecars/<name>/` in the config folder:
  `sidecar.json` (`scope`, `identity`, `local`) and `rules/`, the rules' `sidecar` layer. Its identity arrives as a
  rule at the first `git commit`, `git tag` or `gh`. Its memory is the graph's scope `sidecar:<name>`
  (written with `ouroboros-task graph put`). Not built: secret names, archetype overrides, a `memory add` for a sidecar and
  `local`'s effect on sync.
- Memory written inside a sidecar's scope stays there. A session sees the shared base and its own sidecar, never the
  other.
- The base syncs to every machine. A sidecar marked `local` stays on the machines that have it.

## Harnesses

From [agentic-dev-configs](https://github.com/ericlakich/agentic-dev-configs):

- One canonical archetype; each harness's adapter changes only what its mechanics force.
- A capability table per harness: hooks by event, tool restriction for read-only kinds, per-agent worktree, nested
  spawn, resume, model per spawn. A missing capability has a stated fallback.
- **Report contract:** a worker's last message ends with the line `Status: done|partial|blocked|needs-input after <n>
  passes: <reason>`, before any suggested-reply lines. The budget, stall rule and what each state does are The loop's.
- A change to an agent-facing file (instructions, hooks, archetypes, settings) is flagged at review and never rides
  along with other work.

Where this diverges: there are no fixed model tiers. Which model suits which kind of task is measured and learned.

### Hooks by harness

Checked against each harness's docs on 2026-12-03 ([agents-and-terms](agents-and-terms.md), "Context hooks on each
launch"). Both take the same answer, `hookSpecificOutput.additionalContext`, for the events Ouroboros uses.

| | Claude Code | Codex | Fallback |
|---|---|---|---|
| Given per launch | in the last `--settings`, the one Claude Code reads (the earlier ones dropped; a person's file stays a file), beside the person's own hooks | `-c hooks.<Event>=[…]`, a trust source of its own. Ours first in the person's own last `-c` for the key. Full access: Codex's `--dangerously-bypass-hook-trust` on every start, unless its `--help` was read and doesn't list it. Otherwise Codex stops once at "Hooks need review" (a Needs-you card) until the person trusts it with `/hooks`; the command and timeout never change, so once holds. `codex exec` skips an untrusted hook without a word | the launch brief |
| Cap on added words | 10,000 characters; ours 2,000 | about 2,500 tokens; ours 2,000 characters | the lowest priority left out first, and how many said |
| SessionStart: `startup`, `resume`, `clear`, `compact` | yes | yes (and `fork`) | the launch brief |
| UserPromptSubmit | yes | yes | none: memory waits for the next prompt |
| PreToolUse | yes: Read, Edit, Write, MultiEdit, NotebookEdit (`file_path`), Bash (`command`) | yes: Bash, `apply_patch` (`command`); files are read with shell commands | PostToolUse |
| PostToolUse | yes: every tool that succeeded; a failure is PostToolUseFailure (`error`) | yes: every local and MCP tool, failed too, a command's output as a string without its exit code (so remedies match any command's output), none while it still runs | Stop's sweep of the turn |
| Stop | yes: `last_assistant_message`; `additionalContext` there continues the turn, so ours gives none; a hold is `decision: block` with its `reason`, once (`stop_hook_active`) | yes: `last_assistant_message`; no `additionalContext`; a hold as Claude Code's | — |
| PreCompact | yes: its plain stdout is the summary's instructions | takes no words | SessionStart `compact` gives the bearings and pinned contract again; no failures (Codex gives no exit code) |
| An oversized output cut | PostToolUse's `updatedToolOutput`, in the tool's own response shape; it wins over a person's own redacting PostToolUse hook, so it is off until the person sets it (no dream may), and never while they have PostToolUse hooks of their own | none: Codex's own cut stands | — |
| A worker's read-only reviewer | hooks on: `--settings` JSON inline in its start line, allowed word for word for an install's own entry, never one found on PATH; never a file, which the worker under review could swap | hooks off (`--disable hooks`, so the person's hooks and trust screen stay away from a reviewer nobody watches) | its worker's prompt |

### pi, for direct control (not built)

pi, the pi coding agent CLI, already runs as a task's agent through its own command: Ouroboros knows its process,
names it Pi in the chat and finds its session logs. It gets no context hooks today, so it takes the launch-brief
fallback. On the roadmap it becomes the harness Ouroboros controls directly: pi loads extensions per launch, so the
dispatcher runs inside pi as one, not as a command per event. That gives what the hook protocols can't: the context
assembled each turn (a rule leaves when it stops applying, not only at compaction), the loop contract and budgets
enforced in the loop itself, and the PreCompact and oversized-output policies without a harness's say. Its extension
events and flags are checked against pi's docs before anything relies on them, and it runs only on a provider sign-in
or key whose terms allow a third-party client ([agents-and-terms](agents-and-terms.md)).

## Measuring

- **Ledger:** one row per task: `archetype@hash`, kind, task kind, harness, model, effort, sidecar, stream, Guide,
  tokens in and out, and outcomes. Ids and numbers only, kept locally, like analytics. Tokens come from the session's
  own log on the person's machine; no provider is asked.
- **Outcomes that bad work can't fake:** accepted without being sent back, review rounds, reopened, merged with no
  follow-up fix to the same lines within 14 days, not reverted, the person's 👍 and 👎, tokens per accepted task.
  "Merged" alone never scores.
- **Scorecards** per `archetype@hash`, and per task kind × harness × model × effort.
- **Model routing:** per task kind, a ranked list of harness, model and effort. A Guide's pick defaults to the top, a
  small share tries the next, and a kind with too few tasks keeps its priors: the person's own beliefs, then
  agentic-dev-configs' rule (the cheapest that meets the exit test, the strongest for review).

## Dreamers

A permanent stream at Okeanos's root. Like Okeanos, it can't be removed or archived. It runs in a loop: each of its
six Guides holds one concern and dreams on its own cadence, and each dream is one pass of the loop above, run as a
task of the Dreamers stream: orient on what it reads, plan, change policy through the checker, report in the journal.
Only the dreamers Settings › Agents › Dreamers has on start (`dreamers.on`, by concern; the Gardener unless set). Each
starts in the start folder, labelled `ouroboros.stream=dreamers` and `ouroboros.dreamer=<it>`: a Guide of the stream,
never its lead.
A dream's exit test is that every change it applied passed the checker and its journal entry carries the scorecard or
log evidence for it.

| Guide | Concern | Reads | May change (policy) |
|---|---|---|---|
| Cartographer | Moves spaces into streams by what they are tasked with; proposes nesting, merges and splits | spaces, tasks and their titles, stream membership | stream membership; nesting and new streams only as proposals |
| Reassessor | Reassesses the prompts of idle and low-scoring archetypes and Guides | scorecards, the ledger, failed tasks' logs, the context log | archetype text, as a variant beside the current one; execution policies (`policies.json`) but `output`, which it only proposes; role-file words, as a proposal |
| Router | Updates model routing from the scorecards | scorecards per task kind × harness × model × effort | `routing.json` weights |
| Gardener | Prunes memory and seeding: stream and sidecar memory, each harness's own memory, drift in `AGENTS.md`, context rules. Keeps what agents and the person see (seeds, rule injections, briefs, cards, the minimap's labels) complete, by T1's inventory, and as short as it can be | memory stores, the context log, every seed's size against its budget | memory entries as proposals; context rules (merge, shorten, retire), rule triggers; its scripts; code only as a proposed task |
| Ouroboros | Finds what Ouroboros no longer needs: archetypes, hooks, settings and code paths no task used | the context log, the ledger, settings in use | retires policy; code only as a proposed task |
| Architect | Team layout and channels: which streams need a Guide, who tells whom, which chats are noise | streams, Guides' chats and their news volume | who is told what; new Guides only as proposals |

**Seeding concision is standing work**, not a cleanup: the Gardener's every dream measures each seed against
"Budgets" and the context log, and shortens or retires the rules that never fire, never help or run over; the
Reassessor's moves the words of a role file or archetype that a rule now carries out of the start. A seed over its
budget, a rule that fires with no effect on outcomes, or the same guidance in two places counts toward their next
dream. The budgets and the test that enforces them are mechanism: no dream changes them.

- **Cadence follows token volume.** Each dreamer builds up budget from the tokens the fleet used since its last
  dream, weighted by what it prunes: the Gardener by memory writes and seed growth, the Cartographer by new spaces and
  tasks, the Reassessor by tasks per archetype, the Router by finished tasks, the Ouroboros by settings and code
  changes, the Architect by news volume. It dreams when its threshold is crossed: at most once a day, and at least once
  a week while there is activity. More work, more dreaming. The scheduler checks the thresholds; a dreamer never starts
  its own dream.
- **The dream journal** records each dream: what it saw, what it changed or proposes, and the scorecard evidence.
  Every change can be undone from it. A policy change that passes the checker below applies on its own; the setting
  `dreamers.apply: propose` holds even those for the person. A change to mechanism never applies from a dream.

### What a dream may change

From [Agent harnesses need their eBPF](https://ut-infraai.github.io/2026/12/01/agent-harnesses-need-their-ebpf/)
(UT Austin, 2026-12-01). Harnesses that let agents edit their own code ended up with agents weakening the parts that
enforce the rules. In their tests, one agent rewrote the update checker to pass everything. Another trimmed token
counts in a way that hid a context overflow from itself and from the fallback, and every guardrail approved it. Their
answer is eBPF's split: the harness owns the mechanisms, and agents write policy through narrow, typed hooks that are
checked before they load. Ouroboros takes the same split:

- **Mechanism is out of a dream's reach:** the ledger, token counts, scorecards, the hook dispatcher, sync, the journal
  and the checker itself. A dreamer that could edit how it is measured could make itself look good.
- **Dreams write policy, as data:** archetype text, context rules, routing weights, stream membership, memory
  entries, cadence thresholds, the execution policies below, and the Gardener's scripts: `gardener/*.py` beside the
  archetypes folder, which measure and rewrite (size every seed and card against its ceiling, find duplicated or
  never-read text). The checker lets one land, and a dream run it, only if it names no mechanism path, imports only
  a short list of standard modules, and writes, runs or rebinds nothing: it takes its inputs on stdin and prints
  `{measure, changes}`. Each script's changes are checked alone, so a refused one holds back nothing else. It runs
  under an audit hook that refuses writes, processes, sockets and reads outside the folders it is handed: a vet, not
  an OS sandbox.
- **Checked before it loads.** A deterministic checker runs each policy change against built-in invariants and the
  person's own rules, and a failure goes back to the dreamer as a concrete counterexample. Built-ins: an archetype
  keeps the report contract and every line its parents give it; every task kind keeps a fallback route; a context rule
  fits the hook caps; pruning never touches pinned memory or the journal. The person's rules are written as checks
  where they can be. A prose rule goes to a reviewer only with the before and after beside it, because prose-only
  review rejected harmless changes.
- **Fallback.** A policy that fails while running gives way to the last version that passed, then the shipped one.
- **No meters in a worker's prompt.** Token counts, budgets and scores steer policy and the Dreamers; the acting agent
  never sees them. In the article, a live context meter made agents rush to finish, and success fell from 92% to 52%.
- **Enforced, not asked for.** Budgets and caps are applied by Ouroboros at launch and in hooks, not requested of the
  model. There is no API proxy, which is how the article counts cost and sets effort: Ouroboros stays within hooks,
  local logs and documented flags (agents-and-terms).

**Execution policies a dream may tune, per archetype or task kind.** Each hook is checked against its harness's docs
before anything relies on it:

- **PreCompact:** what the summary must keep: the task, pinned evidence, recent failures. A failure is its command and
  a fixed category, never what the tool printed: these words are the summary's instructions.
- **PostToolUse:** how much of an oversized output enters context, with the whole output saved and its path given. The
  person's alone to set: a dream only proposes it, and it never cuts while they have PostToolUse hooks of their own.
- **Stop:** hold a worker's first attempt to finish once, so it revisits the decisions it would otherwise have asked
  about. With brief guidance at the start, this took Opus from 14 to 22 of 27 coding tasks at the same cost.
- **Model and effort at launch:** the cheapest effort that succeeds varies by task, and always using the highest cost
  up to 5.9×. A retry after a failure steps up. Effort changes only at launch or restart.

**The Reassessor's method, across runs:** for a failed task, go back to just before the first edit and ask the agent
what would have helped. Answers that recur become archetype or policy changes. In the article they were mostly
ambiguity and missing examples, not more effort.

## Every connected machine

The serving machine stays the truth. The person's archetypes and the three role files (`assistant.md`, `worker.md`,
`reviewer.md`) sync both ways with the serving machine by one routine (`Sync.folder`, built from a folder spec), one
file at a time against what the two last agreed with that serving machine (a new one is a first contact). A copy that
loses is kept beside it as `.<name>.conflict-<ms>`, and a delete goes into `.deleted/`, so neither is gone. The role
files are the exception to deletes: every install needs them, so a delete on one side is undone from the other, never
followed (to get Ouroboros's copy back, copy the installer's `.new` over it). Machines that only run tasks get the
person's archetypes with the role files, kept where someone changed them there. Shipped archetypes travel inside
ouroboros-task and are never copied into the person's folder, so there is no `.new` for them. A role file the installer
writes on a linked machine syncs like an edit: whichever machine installs last moves the fleet's role files until the
next install, a first contact takes the serving machine's copy (this machine's is kept as a `.conflict-` copy), and the
role files wait out the installer's sync hold. The installer never takes a copy for the person's edit when it is a
version Ouroboros released (`templates/released.json`), so a synced release causes no `.new`. Still to come the same way:
context rules, sidecars not marked `local`, `streams.json`, `routing.json` and the dream journal.

## Taking over the person's own setup

The person's user-level agent setup hands its workflow mechanics to Ouroboros as each is covered here. Gone already:
a delegation stack and a scratch-pad command, whose parts now live in the `lead` archetype and in task worktrees.
Each row stays in the person's setup until its replacement is built:

| Kept for now | What Ouroboros needs first |
|---|---|
| a ship-and-watch workflow with bot-review triage | skeptical triage of a review bot's findings on a task's PR, and an order for one change that spans repos |
| a "behind main" warning hook | a check that a task's base is behind its remote, at start and before a push |
| a bearings hook in every terminal | 3.1's bearings for every agent, not only Ouroboros's own |
| hand-off files for a fresh session | stream and sidecar memory that a new session picks up |
| a wait-on-anything skill | waiting on any external state, not only GitHub's PR and CI news |
| memory curation | the Gardener |
| one careful reviewer, at most three agents at once | a running cap (`tasks.max_running` is ignored today) and the review policy as settings |

## Build units

Each unit is one task: the files it edits, its exit test (a test that fails before the unit and passes after), and
the units it comes after. `ouroboros_task/` is `mods/tasks/bin/ouroboros_task/`; hook and rule tests are
`test/test_ouroboros_task.py`'s `ContextHooks` and `ContextRules`.

**Built.** 1: names (Guide and Okeanos, display only). 2: the archetype registry over the role files
(`ouroboros-task archetypes`), `--archetype` on tasks, ledger columns in analytics, the person's archetypes synced with
the serving machine, a Guide's archetype by space. 3.1: the hook dispatcher (`ouroboros-task ouro-hook`) on every
launch, with bearings. 3.2: context rules by layer, the report contract, agent-workflow flags. 3.3: a command rule fires on its program's full path,
a `when:` tag on the tag with attributes, and a worker's status nudge after 5 quiet minutes. 3.4: known remedies, a rule's `errors:` matched to a failed tool's output. 3.5: sidecars' scope, rules and identity. 3.6: a prompt gets the stream's and the sidecar's memory it matches (graph scopes
`stream:<id>` and `sidecar:<name>`), once a session. 4.0: the sidebar's
groups named streams, display only. 4.1: streams nest, by a stream's `parent` in the sidebar's shared data. 4.2: a stream's lead Guide (`ouroboros-task stream`, labelled `ouroboros.stream`), its bearings naming its stream, and stream memory (`ouroboros-task memory add|find`, graph scope `stream:<id>`). 4.3: the Dreamers stream (`dreamers` in the sidebar's shared data), kept by the service, never deleted or nested, listing its six Guides (`archetypes/dreamer-*.md`). 6.1: `dreams.py`'s checker (policy is a file in the person's archetypes or rules folder; mechanism is refused with a counterexample) and the dream journal, from which `undo` reverses an applied dream. 6.2: the cadence (`dreams.due`): each dreamer's budget is this machine's task tokens since its last dream, weighted by its own events in the record; the serving machine's scheduler starts or tells its Guide (labelled `ouroboros.dreamer`). 6.3: the Gardener's dream (`dreams.garden`): a person's rule with no injection in 14 days is retired, a seed over its budget takes the Gardener's shorter words only if they are shorter, and `compress` memory drops are checked (never pinned) and journaled as proposals; its scripts (`dreams.run_scripts`) run in the dream, their measurements journaled as evidence. 6.4: the Reassessor's dream (`dreams.reassess`): a task archetype scoring below its parent, or the person's own one idle 14 days, gets the Reassessor's rewrite as a variant (`archetypes/variants/<name>.md`) that a quarter of its tasks start on, scored by its own version, until its score's bounds clear the current version's, above (it replaces the archetype) or below (it retires); a role file's rewrite is a proposal. The Router's (`dreams.route`): the ranking as `routing.json`'s weights beside the archetypes folder, which a start follows over the ledger while every kind keeps a route. 6.5: `dreams.ROWS` holds each dreamer to its row above, refusing anything else with a counterexample. The Cartographer's dream (`dreams.chart`) moves spaces between the sidebar's streams (never into or out of Dreamers), undone from the journal like a file; the Ouroboros's (`dreams.shed`) retires the person's task archetypes no task started as in 14 days, unless a variant runs for one or one in use extends it; the Architect's (`dreams.arrange`) writes `channels.json` beside the archetypes folder, the news each stream's Guides aren't told, never needs-you, failed or ready. 6.6: execution policies (`dreams.policy`), `policies.json` beside the archetypes folder by archetype, then task kind, then `all`, over the shipped one, which a file that doesn't parse gives way to: PreCompact keeps the task and the pinned report contract (mechanism) and the last `failures`, each its command and `failed` or its exit code; PostToolUse cuts an output over `output` characters and saves the whole, its path given (Claude Code; off as shipped, the person's alone to set, as the checker refuses a dream that changes it, and never with PostToolUse hooks of the person's in Claude Code's settings, their `--settings` file or an installed plugin); Stop holds a worker's first `done` once when `hold` is on (off as shipped). Not built: news following `channels.json`, a command a dreamer runs its dream with, and the model-and-effort policy beyond routing's. K1: the knowledge graph's contract and default store, with the loop's
nodes (`ouroboros-task graph`). K2: providers from the settings file's `graph`, `graph check`, and the scheduler's
`graph sync`. 5.1: tokens in and out on each done task's ledger row, read from its agents' Claude Code, Codex and pi
session logs. 5.3: each task's outcomes (`analytics.outcomes`): sent back, review rounds and reopened from its
history; a follow-up fix is a commit within 14 days of done that changes a line the task's own commits (or its squash)
wrote; a revert is a commit whose "This reverts commit" names one of them or its merge; both unknown until merged and,
for a follow-up fix, until the 14 days end; 👍 and 👎 are the person's reactions in its agents' session logs. 5.4: `ouroboros-task scores`, the ledger's done tasks grouped per `archetype@hash` and per task kind × harness × model × effort, each group's outcomes and tokens per accepted task; a task's kind is its archetype's name until tasks carry one. 5.5: a task's first start on its default pick takes its kind's top route from the record's own outcomes (`routing.py`), and 10% try the next (marked `routed`); under 5 done tasks on a known harness, Settings' and the archetype's pick stand; a ledger row names the agent a task ran on when it picked none. L1: `--exit` on tasks, in the brief and the Review card; `ready` without one asks for `--details`. L2:
`ouroboros-task verify` starts a round's reviewers and verifier; the worker's review bullet is one line. L3: `reviewed`
takes pass or fail, `ready` counts only a pass, and `verify` starts the adversary after one. L4: a worker's
Status line moves its task at Stop. L5: `ouroboros-task side`, a todo linked to the task that found it. L6: `ouroboros-task
plan` (new, add, decide, park, show, close, list), the record in the graph with `in-plan` edges; a Guide's SessionStart
names its open plans.

### The knowledge graph

| Unit | Edits | Exit test | After |
|---|---|---|---|
| K1 Contract and default store | new `graph.py`, `cli.py`, new `test/test_graph.py` | the contract's tests pass against the default store: `put` is idempotent, each query answers from fixture nodes, `hello` lists the operations; fixture tasks and terminals derive the loop's nodes and `oversees` edges | — |
| K2 Providers | `graph.py`, `cli.py`, settings (`graph`), `scheduler.py`, `automations.py` (the pass's call) | a fake provider named in `graph` gets the requests; one that sleeps past 300 ms leaves the hook answering without it and its writes replay later; `graph check` fails a provider that breaks the contract; the scheduler's pass runs `graph sync` | K1 |

### 3. Hooks, context rules, sidecars

| Unit | Edits | Exit test | After |
|---|---|---|---|
| 3.3 Command names, message tags, cadence | `ouro.py`, `rules.py` | a rule for `ouroboros-task ready` fires on the command by its full path, as briefs write it; a prompt holding `<ouroboros-github>` gets that rule once; PostToolUse on any tool gives the status nudge once 5 minutes pass without a status, never sooner | 3.2 |
| 3.4 Known remedies | `ouro.py`, `rules.py`, `archetypes/rules/` | a failing command whose output matches a rule's `errors:` gets its remedy once | 3.2 |
| 3.5 Sidecars | new `sidecars.py`, `rules.py`, `layout.py` | a session in a work-scoped folder gets the work sidecar's rules and identity, never the personal one's | 3.2 |
| 3.6 Memory by prompt | `ouro.py`, `sidecars.py` | a prompt matching a stream or sidecar memory entry gets it once, within the cap | 3.5, 4.2, K1 |

### The loop

| Unit | Edits | Exit test | After |
|---|---|---|---|
| L1 Exit tests | `cli.py`, `launch.py`, `commands.py`, `web/plugins/tasks/`, the task's fields in `service/model.ts`, `service/compat.ts`, `web/shared/types.ts` | a task added with `--exit` has it in its brief and card; `ready` on a task without one and without `--details` evidence refuses | — |
| L2 `ouroboros-task verify` | `reviewers.py`, `cli.py`, `launch.py` (`OWN`), new `archetypes/verifier.md`, `shipped_archetypes.py` (`bin/sync-shared`), `templates/worker.md` with its mirrors (`templates.py`, `released.json`, the brief fixture and ceilings) | with a fake hc, it starts one reviewer per Reviewer line plus a verifier, named and labelled as today; the review bullet becomes one line | — |
| L3 Pass or fail, then the adversary | `commands.py` (`reviewed`, `ready`), `cli.py` (`reviewed`'s flags), `reviewers.py`, settings, new `archetypes/adversary.md`, `shipped_archetypes.py` | `reviewed` takes pass or fail and `ready` counts only a pass; after a passing round, `verify` starts the adversary when `review.adversary` is on and not when off; its rounds count in Review rounds | L2 |
| L4 Exit states move tasks | `ouro.py`, `commands.py` | a Stop with `Status: blocked …` sets Needs you with the reason; `needs-input` reaches the Guide, not a card | 3.2 |
| L5 Side tasks | `cli.py`, `commands.py` | `ouroboros-task side` adds a todo in the same space linked to its parent, and the parent's card lists it | — |
| L6 Plan record and the batch | new `plan.py`, `cli.py`, `ouro.py`, `templates/assistant.md` | `plan show` re-derives its tasks' states from the task list; a Guide's bearings after `compact` name its open plans and nothing more | L1, K1 |

### 4. Streams and the Dreamers stream

| Unit | Edits | Exit test | After |
|---|---|---|---|
| 4.1 Nesting | `core/spaces.js` (a stream's `parent` in the sidebar's shared data, which already syncs), `service/actions.ts`, `service/compat.ts`, `web/shared/`, `web/src/` | a stream with a parent shows under it; moving a space between streams persists and syncs | — |
| 4.2 Stream Guides and memory | `service/spaces.ts`, `ouroboros_task/` Guide start, `ouro.py` bearings | a stream's Guide starts with bearings naming its stream, and writes and reads its stream's memory | 4.1 |
| 4.3 Dreamers | `core/spaces.js`, `service/model.ts` (kept like Okeanos), `service/actions.ts` (refusals), `web/src/list.tsx` (its menu), new `archetypes/dreamer-*.md`, `shipped_archetypes.py` | the Dreamers stream can't be removed or archived; it lists six Guides, each composed from `dreamer` | 4.2 |

### 5. Token counts, scorecards, routing

| Unit | Edits | Exit test | After |
|---|---|---|---|
| 5.1 Token counts | `analytics.py`, the ledger | recorded Claude Code, Codex and pi session logs give each task's tokens in and out | — |
| 5.2 Seed sizes | `ouro.py`, `launch.py`, the context log | every task agent's brief, SessionStart answer and rule injected is logged with its size, ids and numbers only | 3.2 |
| 5.2b Guide and reviewer seeds | `service/spaces.ts`, `revive.py`, a reviewer's start | a Guide's start and a reviewer's brief are logged with their size like 5.2's | 5.2 |
| 5.3 Outcomes | `analytics.py` | a fixture repo and task history give each outcome: sent back, review rounds, reopened, follow-up fix within 14 days, reverted, 👍 and 👎 | 5.1 |
| 5.4 Scorecards | `analytics.py`, `cli.py` | `ouroboros-task scores` gives per `archetype@hash` and per kind × harness × model × effort figures matching the fixture | 5.3 |
| 5.5 Routing | new `routing.py`, `launch.py`, `commands.py`'s `begin`, `analytics.py` (a default pick's ledger row) | a kind with too few tasks keeps its priors; past that, the top route is the default and a set share tries the next | 5.4 |

### 6. Dreaming

| Unit | Edits | Exit test | After |
|---|---|---|---|
| 6.1 Journal and checker | new `dreams.py` | a change that drops the report contract from an archetype, or touches a mechanism path, is refused with a counterexample; every applied change undoes from the journal | 4.3 |
| 6.2 Cadence | `scheduler.py`, `dreams.py` | at fixture volumes the scheduler starts the dreamer past its threshold, at most once a day and at least once a week | 6.1, 5.1 |
| 6.3 The Gardener | `archetypes/dreamer-gardener.md`, `dreams.py` | over a fixture context log with a rule that never fires and a seed over budget, a dream retires one and shortens the other, and `compress` proposals go through the checker | 6.2, T1, 5.2, K1 |
| 6.4 The Reassessor and the Router | their archetypes, `dreams.py`, `archetypes.py`'s `for_task` (a variant's share), `routing.py` (reads the weights) | a low-scoring archetype gets a variant run beside it; routing weights move with fixture scorecards | 6.2, 5.5 |
| 6.5 The Cartographer, the Ouroboros, the Architect | their archetypes, `dreams.py` | each dream's journal entry proposes or applies only what its row allows | 6.2 |
| 6.6 Execution policies | `ouro.py`, `dreams.py` | PreCompact keeps the pinned items; an oversized output is cut with its path given; a Stop hold fires once | 6.1 |

### Seeding trim

Each trim moves one area's guidance, a few rows of "Where each piece of guidance arrives", into shipped rules. T1's
inventory names every row's rule id, or the file it stays in, so dropped guidance fails as surely as an oversized seed.

| Unit | Edits | Exit test | After |
|---|---|---|---|
| T1 Budget and inventory gates | `test/test_repo.py`, a ceilings file, an inventory file, a rendered-brief fixture | a fixture seed over its ceiling fails, and so does an inventory row whose rule id or phrase is in neither a rule nor its file; ceilings start at today's sizes and only go down | — |
| T2 The worker's chat words | `templates/worker.md`, `hooks/session-note.sh`, shipped rules, the start's words in `reactions.py`, `feedback.py` and `ouro.py` (`PINNED`) | reactions, mentions, suggested replies and news move to their tags; a worker's SessionStart is at most 250 tokens | T1, 3.3 |
| T3 The worker's finish | `templates/worker.md`, `launch.py` closing line, shipped rules | review, proof, pages and finishing move to their commands; the closing line's ready part is one sentence | T1, 3.3, L2 |
| T4 The worker's tools | `templates/worker.md`, `launch.py` closing line, `browsers.py` browser line, shipped rules | browser, desktop, secrets, the live session and the Herdr mods move to their commands and paths; a worker's brief without its task is at most 600 tokens | T1, 3.3 |
| T5 The Guide's workers and news | `templates/assistant.md`, shipped rules, `core/chat-log.test.js`'s fixture template | starting workers and task news move to their command and tag | T1, 3.3, L6 |
| T6 The Guide's schedules, machines, secrets, usage | `templates/assistant.md`, shipped rules | each moves to its command or words; `assistant.md` is at most 1,500 tokens | T5 |
| T7 The rest | `templates/reviewer.md` (and its upgrade step in `templates.py`), `settings.py` Settings block, `archetypes/lead.md`, `okeanos.md`, `dreamer.md` | each within its budget | T1 |
