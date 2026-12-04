# ouroboros: a team that measures itself

Ouroboros (codename snakeherdr) is upstream `eliasstravik/shepherdr` with one change of shape: the fixed Assistant, worker and reviewer become a team of
archetypes, arranged into streams, with context arriving when it is needed, and a permanent group that watches how
well it all works and changes it. This page is the design. Nothing on it is built until "Built in order" says so.

## Names

| Upstream | Ouroboros | What it is |
|---|---|---|
| Everything | **Okeanos** (oke) | The root Guide: every stream, space and machine, from one chat |
| a space's Assistant | **Guide** | A long-lived team member of a stream or space |
| a sidebar group (`sections`) | **Stream** | A named group of spaces by what they are tasked with; streams nest |
| (none) | **Dreamers** | The permanent stream that arranges the others and dreams |
| `assistant.md`, `worker.md`, `reviewer.md` | **archetypes** | Personas that start generic and specialise |

Okeanos is the world-encircling river, often drawn as a serpent biting its tail, that every stream rises from and
returns to. Its old name, Yggdrasil, still reaches it: as a space's stored Guide archetype, in a chat or by voice.

Upstream's product name is Ouroboros's everywhere: commands, env variables, labels, the herdr-core session, folders,
the service and its port (7790), so an upstream install can stay installed beside this one. `bin/rename-upstream` makes that
rename the same way every time, which keeps upstream releases mergeable (see Upstream); `test/test_rename_upstream.py`
fails while any upstream name is left. Other internal ids (`coordinator`, settings keys) stay upstream's. The two never
run at once (stop one before starting the other), so they share herdr-core's one templates folder, where both name the
role files `assistant`, `worker` and `reviewer`.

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
- A version is the composed chain's content hash; every task records `name@hash`.
- **On the fly:** a Guide that finds no archetype fitting a task writes one, extending the closest, as `draft`.
- **Winners are left alone.** An archetype that scores well is never rewritten. One not picked within its scope for a
  while, or scoring below its parent, is queued for the Dreamers' reassessment: rewrite, split, fold into its parent,
  or delete. A rewrite runs as a variant beside the current version on a share of picks until the scores separate.

## Context, just in time, the same in every harness

A launch brief carries only the task, the archetype's identity paragraph and the report contract. Everything else
arrives through hooks at the moment it becomes relevant.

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
| PostToolUse after a failure | The known remedy for a matching error |
| Stop | The report-contract check and a sweep for agent-workflow changes; the task's outcome for the ledger. It adds nothing to the context, so it never blocks |

- **Context rules** are small files: frontmatter `id`, `paths:` (globs from the repo root), `commands:` (a command's
  first words) or `when:` (words in a message), then a few lines. **Precedence:** `user`, `sidecar`, `repo`, `stream`,
  `space`, `archetype`, then `shipped`. When two layers give a rule of one id, the first one's words go in and the
  text names the other: never one picked silently. Under the cap the last are left out first, and how many is said.
  The person's are in `~/.config/ouroboros/rules/` (a space's in `rules/spaces/<id>/`), a sidecar's in its `rules/`, a
  repo's are its `.claude/rules` with `paths:` (given to Codex; Claude Code reads them itself), an archetype's are the
  ones its `rules:` names (from `archetypes/rules/` beside the person's archetypes, then the shipped ones), and the
  shipped ones travel inside ouroboros-task. A stream's wait for streams. A repo's rules fire by path only. Rules are
  matched first and their ids settled among those that fire, so a rule that doesn't fire never silences another. A
  rule fires once per agent a session (a subagent has its own), and again after compaction.
- Every injection is logged by rule, layer and session in the context log (`context-log/` in the data folder: ids and
  numbers only, kept whether or not personal analytics is on), so the Dreamers see which rules fire and whether firing
  goes with good outcomes. One that never fires, or never helps, is pruned.
- A worker's and a helper's start pins the report contract and the stall rule (Harnesses, below). Stop reads the
  Status line into the context log; a message without one counts as partial, and the agent hears so with its next
  prompt. Stop never makes the agent go on: holding a finish is a policy a dream may tune (Dreamers, below).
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

## Sidecars: personal and work

A sidecar is a context overlay bound by scope, like a chezmoi base with a `.workrc` on top.

- **Scope:** path globs and git remote owners. `work` covers the employer's folders; `personal` the rest.
- **Holds:** context rules, a memory store, identity (git author, `gh` account), secret names (values stay in
  `ouroboros-secret` or the person's vault), and archetype overrides.
- Memory written inside a sidecar's scope stays there. A session sees the shared base and its own sidecar, never the
  other.
- The base syncs to every machine. A sidecar marked `local` stays on the machines that have it.

## Harnesses

From [agentic-dev-configs](https://github.com/ericlakich/agentic-dev-configs):

- One canonical archetype; each harness's adapter changes only what its mechanics force.
- A capability table per harness: hooks by event, tool restriction for read-only kinds, per-agent worktree, nested
  spawn, resume, model per spawn. A missing capability has a stated fallback.
- **Report contract:** a worker's last message ends with the line `Status: done|partial|blocked|needs-input after <n>
  passes: <reason>`, before any suggested-reply lines. A worker takes `needs-input` to its Guide, which decides or
  makes it a Needs you card.
- Every loop has a budget and a stall rule: stop when the same check fails the same way after two different fixes, or
  still fails after 3 fix rounds.
- A change to an agent-facing file (instructions, hooks, archetypes, settings) is flagged at review and never rides
  along with other work.

Where this diverges: there are no fixed model tiers. Which model suits which kind of task is measured and learned.

### Hooks by harness

Checked against each harness's docs on 2026-12-03 ([agents-and-terms](agents-and-terms.md), "Context hooks on each
launch"). Both take the same answer, `hookSpecificOutput.additionalContext`, for the events snakeherdr uses.

| | Claude Code | Codex | Fallback |
|---|---|---|---|
| Given per launch | in the last `--settings`, the one Claude Code reads (the earlier ones dropped; a person's file stays a file), beside the person's own hooks | `-c hooks.<Event>=[…]`, a trust source of its own. Ours first in the person's own last `-c` for the key. Full access: Codex's `--dangerously-bypass-hook-trust` on every start, unless its `--help` was read and doesn't list it. Otherwise Codex stops once at "Hooks need review" (a Needs-you card) until the person trusts it with `/hooks`; the command and timeout never change, so once holds. `codex exec` skips an untrusted hook without a word | the launch brief |
| Cap on added words | 10,000 characters; ours 2,000 | about 2,500 tokens; ours 2,000 characters | the lowest priority left out first, and how many said |
| SessionStart: `startup`, `resume`, `clear`, `compact` | yes | yes (and `fork`) | the launch brief |
| UserPromptSubmit | yes | yes | none: memory waits for the next prompt |
| PreToolUse | yes: Read, Edit, Write, MultiEdit, NotebookEdit (`file_path`), Bash (`command`) | yes: Bash, `apply_patch` (`command`); files are read with shell commands | PostToolUse |
| PostToolUse | yes: Edit, Write, MultiEdit, NotebookEdit | yes: `apply_patch` | Stop's sweep of the turn |
| Stop | yes: `last_assistant_message`; `additionalContext` there continues the turn, so ours gives none | yes: `last_assistant_message`; no `additionalContext` | — |
| A worker's read-only reviewer | hooks on: `--settings` JSON inline in its start line, allowed word for word for an install's own entry, never one found on PATH; never a file, which the worker under review could swap | hooks off (`--disable hooks`, so the person's hooks and trust screen stay away from a reviewer nobody watches) | its worker's prompt |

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

A permanent stream at Okeanos's root. Like Okeanos, it can't be removed or archived. Each of its Guides holds one
concern:

| Guide | Concern |
|---|---|
| Cartographer | Moves spaces into streams by what they are tasked with; proposes nesting, merges and splits |
| Reassessor | Reassesses the prompts of idle and low-scoring archetypes and Guides |
| Router | Updates model routing from the scorecards |
| Gardener | Prunes memory: stream and sidecar memory, each harness's own memory, drift in `AGENTS.md`, context rules that never fire or help |
| Ouroboros | Finds what snakeherdr no longer needs: archetypes, hooks, settings and code paths no task used. It prunes policy itself; code it only proposes, as a task |
| Architect | Team layout and channels: which streams need a Guide, who tells whom, which chats are noise |

- **Cadence follows token volume.** Each dreamer builds up budget from the tokens the fleet used since its last
  dream, weighted by what it prunes: the Gardener by memory writes, the Cartographer by new spaces and tasks, the
  Reassessor by tasks per archetype. It dreams when its threshold is crossed: at most once a day, and at least once a
  week while there is activity. More work, more dreaming.
- **The dream journal** records each dream: what it saw, what it changed or proposes, and the scorecard evidence.
  Every change can be undone from it. A policy change that passes the checker below applies on its own; the setting
  `dreamers.apply: propose` holds even those for the person. A change to mechanism never applies from a dream.

### What a dream may change

From [Agent harnesses need their eBPF](https://ut-infraai.github.io/2026/12/01/agent-harnesses-need-their-ebpf/)
(UT Austin, 2026-12-01). Harnesses that let agents edit their own code ended up with agents weakening the parts that
enforce the rules. In their tests, one agent rewrote the update checker to pass everything. Another trimmed token
counts in a way that hid a context overflow from itself and from the fallback, and every guardrail approved it. Their
answer is eBPF's split: the harness owns the mechanisms, and agents write policy through narrow, typed hooks that are
checked before they load. snakeherdr takes the same split:

- **Mechanism is out of a dream's reach:** the ledger, token counts, scorecards, the hook dispatcher, sync, the journal
  and the checker itself. A dreamer that could edit how it is measured could make itself look good.
- **Dreams write policy, as data:** archetype text, context rules, routing weights, stream membership, memory
  entries, cadence thresholds, and the execution policies below.
- **Checked before it loads.** A deterministic checker runs each policy change against built-in invariants and the
  person's own rules, and a failure goes back to the dreamer as a concrete counterexample. Built-ins: an archetype
  keeps the report contract and its parents' pinned lines; every task kind keeps a fallback route; a context rule
  fits the hook caps; pruning never touches pinned memory or the journal. The person's rules are written as checks
  where they can be. A prose rule goes to a reviewer only with the before and after beside it, because prose-only
  review rejected harmless changes.
- **Fallback.** A policy that fails while running gives way to the last version that passed, then the shipped one.
- **No meters in a worker's prompt.** Token counts, budgets and scores steer policy and the Dreamers; the acting agent
  never sees them. In the article, a live context meter made agents rush to finish, and success fell from 92% to 52%.
- **Enforced, not asked for.** Budgets and caps are applied by snakeherdr at launch and in hooks, not requested of the
  model. There is no API proxy, which is how the article counts cost and sets effort: snakeherdr stays within hooks,
  local logs and documented flags (agents-and-terms).

**Execution policies a dream may tune, per archetype or task kind.** Each hook is checked against its harness's docs
before anything relies on it:

- **PreCompact:** what the summary must keep: the task, pinned evidence, recent failures.
- **PostToolUse:** how much of an oversized output enters context, with the whole output saved and its path given.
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
| a bearings hook in every terminal | step 3's bearings for every agent, not only Ouroboros's own |
| hand-off files for a fresh session | stream and sidecar memory that a new session picks up |
| a wait-on-anything skill | waiting on any external state, not only GitHub's PR and CI news |
| memory curation | the Gardener |
| one careful reviewer, at most three agents at once | a running cap (`tasks.max_running` is ignored today) and the review policy as settings |

## Upstream

Upstream (`eliasstravik/shepherdr`) releases almost daily. A weekly check-in (`.claude/hooks/upstream-checkin.sh`) says
what upstream has that `main` hasn't taken, and changes come in by choice: as their renamed tree, committed onto the
`upstream-renamed` branch and merged from there, so only real conflicts surface (`bin/rename-upstream`'s header has the
commands).

## Built in order

1. Built: names (Guide and Okeanos, display only).
2. Built: an archetype registry over the role files (`ouroboros-task archetypes`), `--archetype` on tasks, ledger
   columns in analytics, the person's archetypes synced with the serving machine, a Guide's archetype by space.
   Settings' three role editors stay as they are.
3. The hook dispatcher, context rules and sidecars.
4. Streams and Dreamers in the space model and the sidebar. Built so far: the name (the sidebar's groups are
   streams, display only); nesting and Dreamers are not.
5. Token counts, scorecards and routing.
6. Dreaming: the policy checker, cadence, the six dreamers, the journal.
