# Install

Ouroboros 3.2.33 is one web app and the service behind it. One script puts everything in Ouroboros's own folder, starts
the service and shares the app on your tailnet. There is one kind of install.

## Requirements

- macOS or Linux, with herdr-core 0.1.17 or newer (`hc --version`).
- python3 3.8 or newer, git, and Claude Code or Codex, installed and signed in.
- Tailscale, signed in: the app is shared on your tailnet only.
- Bun runs the service and builds the app. The installer installs it from bun.sh when it is missing.
- Optional: `gh` (pull requests), `jq` (question cards), an ElevenLabs key for voice and dictation (added in Settings › Voice), the Herdr app.

## Install

```bash
git clone https://github.com/mscottnelson/ouroboros && cd ouroboros
./install.sh --dry-run      # what it would do; nothing is written
./install.sh                # do it
ouroboros doctor            # check it; it prints the link
```

Open the link in a browser on any device on your tailnet. `ouroboros web status` prints it again.

A fresh clone has no built app (`web/dist` isn't in git). The installer builds it with Bun when it is missing or older
than its sources. A build that fails stops the install before anything is written.

## What goes where

| What | Where |
|---|---|
| Everything Ouroboros runs: the service, the built app, `ouroboros-task`, `ouroboros-artifact`, the helpers, the hooks, the installer | `~/.local/share/ouroboros/` |
| What it installed, a sha256 per file | `~/.local/share/ouroboros/installed.json` |
| Helpers on the PATH | links in `~/.local/bin`: `ouroboros-task`, `ouroboros-artifact`, `ouroboros-secret`, `ouroboros-browser`, `ouroboros` (and `ou`, its short name) |
| The agents' instructions | `~/.config/herdr-core/templates/{assistant,worker,reviewer}.md` |
| The service | Linux: `~/.config/systemd/user/ouroboros.service`. macOS: `~/Library/LaunchAgents/dev.ouroboros.service.plist` |
| Question and permission cards | hooks in `~/.claude/settings.json` and `~/.codex/hooks.json`; `--no-hooks` leaves them out. Codex asks once to trust a new hook |
| The "Open Ouroboros" button | `~/.config/herdr-app/mods/open-ouroboros`, and the key Ctrl+Shift+O in `keys.json` when that key is free. Only when the Herdr app is on this machine |
| Notices where 3.1's views were | `~/.config/herdr-app/mods/<each 3.1 mod>`, only when the Herdr app here ran 3.1's views: the main chat says Ouroboros lives in the web app, the rest are blank ([Upgrading](upgrading.md#the-herdr-window-after-32)). `ouroboros window --remove` takes them out |
| agent-browser, for Screens | one on the PATH when it is 0.41.x from 0.41.1, else Ouroboros's own copy in `~/.local/share/ouroboros/agent-browser/<version>/`, and Chrome for Testing in `~/.agent-browser` |
| agent-desktop, for the agents' desktop | one on the PATH when it is 1.3.x from 1.3.1, else Ouroboros's own copy in `~/.local/share/ouroboros/agent-desktop/<version>/` |

Ouroboros's own folder is replaced whole on every update. Never overwritten: an instructions file you changed (the
new one goes beside it as `<file>.new`), a key you set, a Herdr mod named `open-ouroboros` that isn't Ouroboros's
(`--adopt` backs it up and takes it over). What it replaces of yours goes to
`~/.local/share/ouroboros/.ouroboros-backup/<time>/` first.

Last, the install checks that it is whole, as `ouroboros doctor` does. When it isn't, it says `NOT DONE` with each `✗`
reason.

## Options

```text
./install.sh [--root DIR] [--dry-run] [--adopt] [--no-hooks] [--no-build] [--force] [--port N] [--https-port N]
ouroboros update      the same again, from the checkout it was installed from (git pull it first)
                      [--commit SHA] that commit as committed, never the working tree; [--gentle] the service never stops
ouroboros doctor      [--root DIR]: checks the install and says how to update
ouroboros uninstall   [--root DIR] [--dry-run]
ouroboros web status  which machine serves the app, and its link
ouroboros where       every folder Ouroboros keeps data in
```

- `--port N` moves the service off `127.0.0.1:7790`. `--https-port N` shares the app on another tailnet port than 443.
  Updates keep both. [The app](web.md) has more.
- `--root DIR` installs under another folder instead of your home: a scratch try you can look through. It starts
  nothing there.
- `--force` installs although a check failed, or switches from 3.1 while tasks are working.
- Main lands by itself on an install made from a git checkout: once the checkout's `main` has stayed on a new
  commit for a minute, the serving machine runs the checks for what it changed in a copy of that commit (a suite
  already failing at the installed commit holds it back only for a test that newly fails), then
  `ouroboros update --commit <it> --gentle`. A web app change swaps in with the service running (each page updates once
  nothing would be lost); any other change waits for a quiet moment (no call, nothing on its way), then the service
  stops while its files change, as every install does; agents keep running. A failed install, or one that isn't whole,
  puts the last commit back. It acts only when main moves past what it installed: never mid-merge, never again on a
  commit that failed, and not over a branch or changed tree installed by hand. Anything that moves main lands,
  a task's own merge included. Settings › Machines › Install main as it lands turns it
  off. How it went: `~/.local/share/ouroboros/tasks/.main-lands/`.
- `--web`, `--guard` and `--keys` from 3.1 are still accepted and do nothing.

## Doctor

`ouroboros doctor` checks every file it installed, the links, that `ouroboros-task` runs, the hooks, the programs it
needs, where your data is, that the service answers, and where the app is served. It prints `✓ whole` or each `✗`
with the fix. It also says how this install updates.

## Coming from 3.1

`ouroboros update` does the switch. [Upgrading](upgrading.md) says what it does and what carries over.

## Other machines

Nothing to install by hand. `ouroboros-task` copies itself, `ouroboros-artifact`, `ouroboros-secret`, `ouroboros-browser` and the
agents' instructions to every linked machine. While an install or update replaces one of those, a sync hold
(`sync-hold` in `~/.local/state/ouroboros`) stops every copy until `ouroboros doctor` finds the install whole. So a
half-done copy never reaches every machine.

`ouroboros web install-on <machine>` installs the whole of Ouroboros on a linked machine, for serving the app from
there ([The app](web.md)).

## agent-browser

Screens use [agent-browser](https://github.com/vercel-labs/agent-browser). Ouroboros pins 0.41.1 and works with any
newer 0.41.x. When there is none, install, update and an agent's first `ouroboros-browser` command install Ouroboros's
own copy: the release binary for this machine, checked against the pinned checksum. No npm, no sudo, nothing global.
`ouroboros uninstall` removes it.

```bash
ouroboros-browser --install    # install or repair agent-browser and Chrome now
ouroboros-browser --status     # what is here, as JSON (doctor's line comes from it)
```

A failed try waits 10 minutes before the next automatic one. A scratch `--root` install downloads nothing.

## agent-desktop

The agents' desktop (`ouroboros-desktop`) uses [agent-desktop](https://github.com/vercel-labs/agent-desktop). Ouroboros
pins 1.3.1 and works with any newer 1.3.x. As with agent-browser, install, update, `ouroboros-task machines sync` (on the
machines it reaches) and an agent's first `ouroboros-desktop` command install Ouroboros's own copy: the release archive
for this machine, checked against the pinned checksum. No npm, no sudo. `ouroboros uninstall` removes it.

```bash
ouroboros-desktop --install    # install or repair agent-desktop now
ouroboros-desktop --status     # what is here and what is missing, as JSON (doctor's lines come from it)
```

On a Mac, only you can switch on what it needs there, and `ouroboros doctor` says which is still off: Accessibility
and Screen Recording for agent-desktop (System Settings › Privacy & Security; `ouroboros-desktop permissions --guide`
opens the page), Screen Sharing with "VNC viewers may control screen with password" (System Settings › General ›
Sharing, the i button beside Screen Sharing), and that password given to Ouroboros as the secret
`SCREEN_SHARING_PASSWORD`.

## What Ouroboros contacts

Only what you set up yourself:

- **Machines you linked** in herdr-core, over that same link: their spaces, tasks, health and artifacts.
- **GitHub**, through `gh` and git, for your tasks' own repos.
- **ElevenLabs**, with your key only, for voice and dictation when you use them.
- **Your devices' push services**, when an alert goes to a device you turned alerts on for.
- **This machine's own Tailscale**, to share the app on your tailnet. Never Funnel.

It never tries ssh to hosts in your `~/.ssh/config` or to your Tailscale peers on its own. `ouroboros-task machines find`
lists the hosts it could try, and tries each once only with `--go`.

## Where your data lives

`ouroboros where` prints every path.

```text
~/.config/ouroboros/          settings.json, model-picks.json
~/.local/share/ouroboros/     tasks/, artifacts/, secrets/ (owner-only), worktrees/, and Ouroboros's own code
~/.local/state/ouroboros/     service/ (its token and log), browser/ (the agents' sign-ins), secret-drop/
~/.cache/ouroboros/           safe to delete (macOS: ~/Library/Caches/ouroboros)
```

`OUROBOROS_HOME=<folder>` puts all four under `<folder>/{config,data,state,cache}`. Otherwise `XDG_CONFIG_HOME`,
`XDG_DATA_HOME`, `XDG_STATE_HOME` and `XDG_CACHE_HOME` are honoured. Set them before installing: the installer writes
them into the service's unit. The unit also sets `HC_SESSION=ouroboros`, so the service's agents run in Ouroboros's
own herdr-core session; `ouroboros doctor` says when a unit lacks it, and `ouroboros update` writes it. Task worktrees go to `~/.local/share/ouroboros/worktrees` unless `tasks.worktree_root`
in the settings file names another folder.

## Uninstall

`ouroboros uninstall` stops the service and removes what it installed: its files, links, hooks, the Herdr button and
its key. It puts back what the install replaced. A file you changed stays. Your data stays too: tasks, worktrees,
artifacts, secrets and settings.
