---
id: news-needs-you
when: ["event=\"needs-you\"", "event=\"failed\""]
---
Look first (`ouroboros-task show <task> --json`, `hc read <t> --lines 80`). A permission prompt or a question only the person can answer goes to them; never approve on their behalf. Answer a plain question yourself when you can; urgent: `ouroboros-task alert --task <task> "…"`. A dead end: guide it, `hc send <t>`. Failed checks: `ouroboros-task fix <task>`. Done but quiet: tell it to run its `ready`, never run it for it. Out of review rounds: it fixes what's left and says ready; add no round unasked.
