# The app

Ouroboros is one web app, the same on a phone, a tablet and a desktop. This page says where it is, who gets in and
how it runs.
What a chat's box takes besides messages (`!` commands) and its keys: [The chat](chat.md).

## Where it is

`https://<this machine's tailnet name>/ouroboros/`, shared only on your tailnet with `tailscale serve`. Never Funnel,
never the open internet. `ouroboros web status` and `ouroboros doctor` print the link. Where the Herdr app is
installed, its "Open Ouroboros" button (Ctrl+Shift+O) opens it.

It needs Tailscale running on the serving machine. Without it the service still runs, with no link.

Another HTTPS port: when something else on the machine holds the tailnet's 443, `ouroboros web https-port 8443` moves
the app to `https://<name>:8443/ouroboros/` within seconds. `./install.sh --https-port 8443` sets it at install.
Updates keep it. `ouroboros web https-port 443` goes back. When sharing fails, `ouroboros doctor` says tailscale's
own reason.

## Who gets in

There are no accounts and no sign-in screen. Only the tailnet login that owns the serving machine gets in: Tailscale's
own identity header, checked against the connection it came on (`service/auth.ts`). A page from anywhere else can't
change anything: writes need the app's own origin. A caller on the machine itself uses the token in
`~/.local/state/ouroboros/service/token`, on 127.0.0.1.

An artifact's page runs in a frame that cannot reach the app.

## How it runs

- One always-on service per machine, `~/.local/share/ouroboros/service/main.ts` on Bun, kept running by
  `systemctl --user` (`ouroboros.service`) or launchd (`dev.ouroboros.service`). It listens on `127.0.0.1:7790` only
  (`./install.sh --port <n>` for another).
- It reads and acts through herdr-core (`hc`) and `ouroboros-task`. It serves the built app from `web/dist` and sends
  the page one snapshot over a socket, again whenever something changes.
- Ouroboros's chats, tasks and terminals run in a herdr-core session of their own, named `ouroboros`. They don't show
  in the Herdr app, and the Herdr app's terminals don't show in Ouroboros.
- Yggdrasil is one agent in the home folder of the serving machine. Each space has its own agent in its folder.
- A status is worked out by plain rules from the agent's own report and facts Ouroboros knows
  (`web/shared/view.ts`). No model sits in that path.
- Every feature of the page is a plugin ([Plugins](plugins.md)).
- Voice and dictation use ElevenLabs with your own key. Add it in Settings › Voice: it says whether voice is set up,
  takes the key in a masked box (kept with your secrets, never shown again), tests it, and removes it. Talk or the mic
  without a key opens that page.
- The key is the secret `ELEVENLABS_API_KEY` (Everywhere), so adding it in Settings › Secrets or with
  `ouroboros-secret set ELEVENLABS_API_KEY` is the same key: whichever was saved last is the one used. An old
  `~/.config/herdr-app/secrets/elevenlabs.env` with `ELEVENLABS_API_KEY=` still wins over it while it is there;
  Settings › Voice says when the key comes from that file.
- Test asks ElevenLabs for one voice agent with the key (free). A key needs access to ElevenLabs Agents (Talk) and
  Speech to Text (dictation). The voice itself is fixed; there is no voice to choose.

## Serve from an always-on machine

A laptop sleeps, and its app with it. Serve it from a machine that stays on instead: a Mac mini, a cloud VM, any
machine linked over herdr-core.

```bash
ouroboros web serve-from <machine>     # move it there
ouroboros web serve-from here          # move it back
ouroboros web status                   # which machine serves it, and its link
```

A move installs Ouroboros on that machine over the link or brings it up to date, copies the shared data, the settings
and the agents' instructions over, then tells every machine. The new one shares `https://<its name>/ouroboros/` and
the old one stops. `--take-link` sets aside a `/ouroboros` that machine already shares to something else; moving away
puts it back. The machine needs Python 3.8+, herdr-core and Tailscale.

- The serving machine holds the shared data: the list of spaces and streams, the settings file and the agents'
  instructions. Every other machine's service reads and writes it there, through herdr-core's link.
- Each machine with a service runs its own schedules and task checks. Push alerts and the glance feed
  ([glance.md](glance.md), [native-chat.md](native-chat.md)) come from the serving machine only.
- Secrets live in one vault, on the serving machine unless you moved them (`ouroboros secrets move-to <machine>`,
  `ouroboros secrets where`).
- Phones subscribed to the old link's alerts subscribe again on the new one.
- ouroboros-task decides which machine serves from the same record the service believes: one naming a machine this one
  no longer links (`hc machine rm`) is ignored, and so is one with no usable time. A machine with a service whose
  record names a machine it doesn't link serves itself, and runs its own home round. Any two serving machines, with or
  without such a record, settle who keeps the overview with `lead_of`: when one links the other and not back, the one
  that is linked to and doesn't link back leads; when they link each other, the one more machines link to, then the
  lower core id; when neither links the other, each keeps its own. A machine that never ran the service and has no
  record only runs tasks.
- ouroboros-task always reads Ouroboros's herdr-core session, `ouroboros` unless `OUROBOROS_SESSION` names another (an
  empty value reads as `ouroboros`). The service treats an empty `OUROBOROS_SESSION` as herdr-core's default session.
  A service installed that way keeps its records there, which ouroboros-task doesn't read to decide who serves (an
  update's carry-over can copy its host record across): it shows no Yggdrasil for that machine unless a carried-over
  host record names it, though its home round still runs while the service is up. `ouroboros doctor` flags a unit that
  doesn't set the session, but not when doctor itself runs with `OUROBOROS_SESSION=""`.

## The demo

```bash
bun install && bun run build
bun web/demo/serve.ts [port]      # 127.0.0.1:7799 unless you name another
```

It serves the built app with a fictional day instead of the service. Nothing is wired to a real agent. `?case=empty`
in the address shows a first day with nothing yet, and `?case=down` a machine that can't be reached.
