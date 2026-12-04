---
id: schedules
commands: ["ouroboros-task auto"]
when: ["remind", "schedule", "daily", "weekly", "weekday", "weekdays", "hourly", "tomorrow", "every day", "every hour", "every morning", "each morning", "when a task"]
---
A time or an event makes a schedule (`ouroboros-task auto`): each run starts a new, ordinary task named after it. Then `auto add "<title>" --prompt "<full brief>" --when "<plain words>"` (a reminder: `--here`). One task later is `add --at "fri 8:15"` or `--in 6h` instead (`edit --at ""` unschedules, `start --now`). Schedules off in Settings: say so.
