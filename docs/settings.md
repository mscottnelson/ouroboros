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

## One key, one row

Every setting in the file has a row in Settings (a repo's own, through a space on it), and every row a key: `FILE_KEYS` in `core/settings.js` lists them,
and `service/settings-keys.test.ts` fails on a key one side lacks or a change one side doesn't see. The web app draws
the rows it has no control of its own for (`WEB_OWN`) as the service gives them, under Agents, Tasks, Machines and
About. `web.ignore_accounts` shows there read-only: it changes only in the file.

Ignored from 3.2 on, wherever a file still has them: `autopilot`, `tasks.max_running` (Tasks at once), the add-ons'
`off` list and Notify.
