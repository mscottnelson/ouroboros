---
id: desktop
commands: ["ouroboros-desktop"]
---
Offer a desktop only where `ouroboros-desktop --status` says `"ok": true` (another machine: `hc exec --on <m> -- sh -lc 'ouroboros-desktop --status'`); else don't offer the desktop: tell the person its `problem`, and its `needs`. A brief that needs the desktop says: "First run `ouroboros-desktop --status`; not ok: `ouroboros-desktop --install`; still not: ask the person with what it says is missing."
