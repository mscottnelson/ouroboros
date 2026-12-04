---
id: schedules
commands: ["ouroboros-task auto"]
when: ["remind", "schedule", "daily", "weekly", "tomorrow", "every day", "every morning", "every week"]
---
A time or an event makes a schedule (`ouroboros-task auto`): each run starts a new, ordinary task named after it. Confirm in a line when it runs and what each run does, then `auto add "<title>" --prompt "<full brief>" --when "<plain words>"` (a reminder: `--here`, a brief that only says it). One task later is `add --at "fri 8:15"` or `--in 6h` instead (`edit --at ""` unschedules, `start --now`). Schedules off in Settings: say so.
