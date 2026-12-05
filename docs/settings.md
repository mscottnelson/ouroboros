# Settings

Settings is one window. Open it from the foot of the list. On a phone it is a list of sections that each push in.

## The sections

| Section | What is in it |
|---|---|
| General | Theme, Chat width, Motion, and "Alerts on this device": Needs me, Everything or Off. Kept in that browser |
| Agents | What Chats, Tasks and Reviews run on. Each row opens the picker with Agent, Model, Effort, Speed and Permissions. Agent budget: how much a space's Guide runs at once, weighed by model ([below](#agent-budget)) |
| Tasks | Review by a second agent, Merge ("When I mark it as done", "When all checks pass", "Right away"), Proof, Publish to GitHub |
| Secrets | Add or replace a secret. Agents use it by name and never see it |
| Machines | Each machine's agents, processor, memory and disk. Add a machine. Open desktop, where a machine has one. New spaces start in: the folder a new space and Okeanos's and Home's terminals start in, for every machine or one's own (empty: `~/Code` when it's there, else `~/dev`, else `~`; Claude Code doesn't trust `~`). The page sets every machine's; a machine's own is set by a Guide or voice (`machine.start_folder@<machine>`) |
| Usage | How much of each plan your agents have used, with reset times |
| Plugins | A switch for Terminal, Screens, Voice, Schedules and Reactions ([Plugins](plugins.md)) |
| Personal analytics | How you use Ouroboros, kept only on your machines: on or off, your numbers, see, export or delete it ([analytics.md](analytics.md)) |

## What each setting does

Each row's ⓘ says what it changes and its default: hover or focus it on a desktop, tap it on a phone. The words live in
`HELP` in `core/settings.js`, keyed by each row's key; `bun bin/settings-help` writes them here.

<!-- settings-help -->
| Setting | What it does |
|---|---|
| `role.coordinator` | What a space's Guide runs on: agent, model, effort, speed and permissions. It plans the work and starts a task for each part. |
| `role.worker` | What tasks run on. Each task's agent does that one task; a task can pick its own. |
| `role.reviewer` | What checks a task's work when Review is on. Default: the other CLI than the task's. |
| `web:reviewBoth` | With Review on, Claude Code and Codex each check every task, instead of one of them. Default: off. |
| `guide.archetype` | Who this space's Guide starts as: its standing instructions. Applies at the Guide's next start. |
| `backup.agent` | The other CLI takes over a task once when its agent can't go on. Default: on. |
| `agents.reactions` | Agents react to some of your messages with an emoji, as a person would. Default: on. |
| `agents.suggestions` | Your agents suggest up to three replies you'd likely send next, or one per option when they ask, as bubbles above the box: tap one to send it. Default: on. |
| `agents.feedback` | When Ouroboros itself misbehaves, agents offer once to file it as a GitHub issue, only with your yes. Default: on. |
| `agents.feedback_repo` | Where feedback issues go, as owner/name. Empty: Ouroboros's own repo. |
| `agents.budget` | How many tasks a space's Guide runs at once, weighed by model: one unit is 20 Haiku, 7 Sonnet, 3 Opus or Sol, or 1 Fable or Astra. Past it a task still starts, and its Guide is told to queue the next instead. Default: 1 unit; Off has no budget. |
| `dreamers.on` | Which dreamers start when they're due, by concern. The others never start. None: no dreams. Default: Gardener. |
| `agents.weights` | Units per model family, over Ouroboros's; a family:effort key wins for that effort. Empty: Ouroboros's. |
| `agents.codex_perm` | What Codex starts in when you haven't picked a mode for that task, Guide or chat. Full access runs without asking or a sandbox. Read only changes nothing; Auto works in the folder and asks for more; Approve lets Codex's own review answer instead of you. Default: Auto. |
| `tasks.merge` | When a task's work merges. When I mark it as done: only when you mark it as done. When all checks pass: once it's ready and all its checks pass. Right away: as soon as it's ready. Default: When I mark it as done. |
| `tasks.review_rounds` | Before a task is Ready for review, a second agent checks its work and the task's agent fixes what it finds. Default: off. |
| `tasks.must_fix` | What the agent fixes before it says ready. It lists the rest. Default: Major and up. |
| `tasks.adversary` | After a round passes, one more reviewer attacks the change. Auto: a change to auth, secrets, sandboxing or hooks. A task's --set review.adversary wins. Default: Auto. |
| `tasks.proof` | Each task shows real proof of its work on one page, linked from where you mark it as done. Default: on. |
| `tasks.archive_after` | Done tasks move to Archived, with their chat and summary. Default: 1 week; Off keeps them in Done. |
| `tasks.worktrees` | In a git repo, each task gets its own worktree and branch. Off: tasks work in the folder itself. Default: on. |
| `tasks.worktree_root` | Where new tasks' worktrees go. Empty: Ouroboros's own folder. |
| `tasks.github` | A ready task pushes its branch and opens a pull request. Off: nothing goes to GitHub, and marking it as done merges it here. Default: on. |
| `tasks.lean_start` | Claude task agents start without your skills and MCP servers, with their tools named. An archetype can say its own. Starts lighter, for tasks that don't need them. Default: off. |
| `tasks.base` | New tasks branch from it and merge into it. Empty: the branch the folder has checked out. |
| `tasks.branch` | New tasks' branches. {slug} is the task's title; a name already taken gets -2. Default: task/{slug}. |
| `tasks.claude_flags` | Extra flags for Claude Code when it runs a task, as you'd type them. A task can set its own. Empty: the level above's; "none": no extra flags. |
| `tasks.codex_flags` | Extra flags for Codex when it runs a task, as you'd type them. A task can set its own. Empty: the level above's; "none": no extra flags. |
| `tasks.setup` | A shell command run in each new worktree first. If it fails, the agent doesn't start and the task says why. Empty: nothing. |
| `tasks.start_notes` | Steps its agent does before the work. Empty: nothing. |
| `tasks.finish_notes` | Steps its agent does before it says the task is ready. Empty: nothing. |
| `tasks.accept_command` | A command Ouroboros runs in the repo once it's done, to clean up what it made. $OUROBOROS_TASK_ID, $OUROBOROS_TASK_BRANCH and $OUROBOROS_TASK_WORKTREE say which task. Empty: nothing. |
| `automations.enabled` | Tasks an agent set to start on a schedule or an event. Off: none start. Default: on. |
| `machine.start_memory` | New tasks there wait while more memory is in use. Default: 80%. |
| `machine.start_load` | New tasks there wait while it's busier. The 1-minute load, as a share of all its cores. Default: 100%. |
| `machine.start_disk` | New tasks there wait while the disk is fuller. Its home or /tmp, whichever is fuller. Default: 90%. |
| `machine.low_priority` | Task agents start below the Guide and your apps, and are ended first when memory runs out. Default: on. |
| `machine.worker_memory` | A worker over it is slowed down, not ended. Applies to tasks started after a change. Default: off. |
| `machine.start_folder` | New spaces, and Okeanos's and Home's terminals. Empty: ~/Code when it's there, else ~/dev, else ~. |
| `machine.update_from_main` | When main moves in the checkout Ouroboros was installed from, this machine installs it once its checks pass, without stopping anything. On by default for an install from a checkout. |
| `machine.home` | Each machine's Home Guide watches its disk, load and processes. Default: on for this computer, off for the others. |
| `web.ignore_accounts` | macOS accounts the web app lets through on this Mac. Changed only in the settings file (web.ignore_accounts). |
| `web.links` | How the chat links short references, in GitHub's autolink forms: shop#12 and shop@a1b2c3d by a default owner or a repo's full name, TICK-12 by a key prefix and its URL. Changed only in the settings file (web.links). |
| `web:plugins` | Every feature is a plugin. Turn off what you don't use: it leaves the app until you turn it back on. |
| `web:shortcuts` | Single letters work as shortcuts while you aren't typing in a box. Off: only shortcuts with a modifier key. Default: on. |
| `web:analytics` | Ouroboros records how you use it, kept only on your machines: see, export or delete it here. Default: on. |
| `device.theme` | The app's colours. System follows your device's light or dark mode. Default: System. |
| `device.width` | How wide a chat's messages and its message box run on a wide screen. Default: Narrow. |
| `device.motion` | Reduced keeps the app's animations to a minimum. System follows your device's setting. Default: System. |
| `device.sides` | Which side the chat sits on when a pane is open beside it, for this layout on this device. |
| `device.awake` | Keeps this device's screen from sleeping while the app is open. Default: off. |
| `device.alerts` | What this browser alerts you about: Needs me, Everything or Off. Needs me is an agent waiting on you or a task ready; the second adds tasks done. Default: Needs me. |
<!-- end settings-help -->

## Permissions

Permissions in the picker lists the agent's own modes. Claude Code: Default, Auto, Accept edits, Plan, Bypass. Codex:
Read only, Auto, Approve for me, Full access.

Codex's Approve for me starts it with `--approve-for-me`. It works in the folder as Auto does, but when it needs more
(the network, a file outside the folder), Codex's own automatic review answers instead of you: a safe step runs, a
risky one is refused and the agent tells you why and asks. No permission card waits on you first. It is the nearest to
Claude Code's Auto, and a switch between the two CLIs carries it that way. It needs a Codex that has `--approve-for-me`
(0.163 has it). For one task: `ouroboros-task add|edit|start <task> --permission approve`.

## Task settings follow the repo

The settings that shape a task (Tasks and Reviews run on, Review, Merge, Proof, base branch, branch names, worktrees,
Publish to GitHub, notes, extra flags) are the repo's (or plain folder's) the task works in, on its machine, whichever space started it.
A task gets Everywhere's, then its repo's, then its own (`ouroboros-task add --set`). `ouroboros-task show` and
`ouroboros-task config` say where each value comes from.

Publish to GitHub (`tasks.github`, on by default) off for a repo keeps its tasks here, as in a repo with no GitHub:
ready pushes nothing and opens no pull request, Accept merges into the base branch here, and nothing watches GitHub's
checks or comments. A pull request a task opened before it went off is left open on GitHub; the task merges here at
its own tip.

Settings › Tasks has "Applies to" at the top: Okeanos, or a repo picked from a searchable list (the repos and
folders that have tasks or a space, by machine). On a repo, each row says "Same as Okeanos", or "Set here" with
Reset.

## A space's own settings

A space's menu › Settings opens the window for that space: Agents (its own Guide, "Chats"), Tasks and Secrets.
Its Tasks page lists the repos its tasks work in, each opening that repo's settings. A space on a repo has
Repo settings in its menu too.

A secret added there is for that space only.

How agents should work is not a setting: they read the repo's or folder's `AGENTS.md` (or `CLAUDE.md`) and their own
global file, as they do anywhere. The Instructions setting older versions had is gone; the update kept what you wrote
there in `~/.config/ouroboros/old-instructions.md`, to move into an `AGENTS.md` yourself.

The picker in a message box changes that one chat or task. What new chats and tasks start with is set in Agents.

## Agent budget

Each space's Guide has a soft budget for the task agents running there at once, weighed by model cost. One unit is
20 Haiku, 7 Sonnet, 3 Opus or Sol, or 1 Fable or Astra; a model it can't tell, or none named (the CLI's default),
weighs as Opus. The default is 1 unit, set in Settings › Agents › Agent budget for every space or one (`agents.budget`;
Off is 0). It never blocks: when `ouroboros-task add`, `start` or `resume` takes the space over it, the command still
works, says how far over and which running tasks weigh most (`budget` in `--json`), and the Guide's news gets one
`over-budget` line. A worker's own helpers (its reviewer) aren't counted.

Budget weights (`agents.weights`), Everywhere's or a space's own, go over Ouroboros's
(`{"haiku": 0.05, "sonnet": 0.143, "opus": 0.333, "sol": 0.333, "fable": 1, "astra": 1}`). A key can name an effort
too, `"fable:max": 2`, which wins over the family's for that effort.

## Service tiers

Open **Speed** next to **Effort** in a chat or task, when starting a task, in a schedule's Edit form, or in the
chat, task and reviewer defaults in Settings. Task and reviewer defaults can also be set per repo. The Android
install uses the same web picker. To pick a tier while asking a chat to add a task, name it in your request.
In the CLI, use `--speed standard|fast|ultrafast` on task add, edit or start, `--reviewer-speed` for its review,
or `--set speed=fast` when adding or editing a schedule.

Standard is always available. Faster tiers can cost more.

- **Codex** reports tiers per model for the CLI and account on that machine. In the catalog checked on
  November 27, 2026, GPT-6.2 Sol offered Fast and Ultra-fast. GPT-6.2 Astra, GPT-6.1 Terra and Sol,
  GPT-6 Astra, Sol and Luna, and GPT-5.6 Sol, Terra and Luna offered Fast. OpenAI also lists GPT-6.2 Astra,
  GPT-6 Astra and GPT-6.1 Sol for Ultra-fast through its API. The picker uses the tiers Codex reports.
  `priority` is the older name for Fast. `ultrafast` is its own tier. Use the picker in a running chat
  to switch in place, or use Codex's `/fast` and `/ultrafast` commands.
  [Fast mode](https://developers.openai.com/api/docs/guides/fast-mode), [Ultrafast mode](https://developers.openai.com/api/docs/guides/ultrafast-mode)
- **Claude Code** reports Fast for supported models through its SDK model list. Anthropic lists
  Fable 5.2 and Opus 5.5, plus Opus 5 and Opus 4.8 in preview. Opus 4.8 Fast is due to end
  November 30, 2026. Sonnet and Haiku use Standard. Fast depends on the account and provider.
  The picker uses Claude Code's `/fast` in a running chat.
  [Claude Code fast mode](https://code.claude.com/docs/en/fast-mode)
- **Other agents** launched through Herdr use their own settings. Ouroboros's model and service-tier
  picker integrates Claude Code and Codex. OpenCode's provider variants and Pi's extensions can set
  their own model options. [OpenCode models](https://opencode.ai/docs/models), [Pi documentation](https://pi.dev/)

## Where they are kept

`~/.config/ouroboros/settings.json` on the serving machine: `everywhere`, `repos[<folder>]` for a repo's task settings
(another machine's as `repos["<machine>:<folder>"]`), and `spaces[<space id>]` for what is a space's own. The update to
this version moved each space's task settings to its repo, or, for a space whose tasks all work elsewhere (root, on
`/`), to each repo they work in; what went elsewhere is said once and listed in `settings-moved.md` beside the file.
`ouroboros-task` reads it each time, and turns Review, Merge and Proof into lines of each task's brief. When the app is
served from another machine, its service keeps the file in step with that machine (`service/sync.ts`).

Secrets live in one vault, `~/.local/share/ouroboros/secrets/vault.json`, on the machine that keeps them.

## macOS service accounts

On macOS 27, a background service account can keep the web app from letting you in. If the refusal says another
person has processes on this Mac, you can list trusted service accounts in `everywhere.web.ignore_accounts` in
`~/.config/ouroboros/settings.json` on the Mac that serves the app. Add this inside the existing `everywhere` object,
keeping your other settings:

```json
"web": {
  "ignore_accounts": ["mfe"]
}
```

Use each account's exact short name. The list is empty by default. Remove a name or set the list to `[]` to undo
the exception. The next request picks up the change. Check the list again if you move the web app to another Mac.

This weakens the web app's check when macOS hides who opened a connection. A listed account could pretend to be
you and get into Ouroboros from that Mac. List only service accounts you trust with that access.

## Reference links

Guides write references short, in GitHub's autolink forms: `shop#12`, `acme/shop#12`, `shop@a1b2c3d`, `TICK-12`. The
chat turns each into a link by `everywhere.web.links`: `owner` for a bare repo name, `repos` for a short name's full
one, and `autolinks` in GitHub's own shape (a key prefix and a URL template with `<num>`). Nothing is built in; one
it can't resolve stays as written.

```json
"web": {
  "links": {
    "owner": "acme",
    "repos": { "site": "northwind/website" },
    "autolinks": [{ "key_prefix": "TICK-", "url_template": "https://tracker.example.com/browse/TICK-<num>" }]
  }
}
```

## One key, one row

Every setting in the file has a row in Settings (a repo's own, through a space on it), and every row a key: `FILE_KEYS` in `core/settings.js` lists them,
and `service/settings-keys.test.ts` fails on a key one side lacks or a change one side doesn't see. The web app draws
the rows it has no control of its own for (`WEB_OWN`) as the service gives them, under Agents, Tasks, Machines and
About. `web.ignore_accounts` and `web.links` show there read-only: they change only in the file.

Ignored from 3.2 on, wherever a file still has them: `autopilot`, `tasks.max_running` (Tasks at once), the add-ons'
`off` list and Notify.
