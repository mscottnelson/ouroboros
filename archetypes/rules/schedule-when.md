---
id: schedule-when
commands: ["ouroboros-task auto add", "ouroboros-task auto edit"]
---
`--when` is plain words, this machine's time zone: "weekdays 9:00", "daily 9:00,17:30", "every 2 hours on weekdays from 8:00 to 18:00", "once fri 9:00"; events "when a task is merged|done|ready|added|stalls|fails", "when checks fail", "when a task needs me"; or both. Refused words: fix and retry, unclear ones ask and leave it. Events are this folder's tasks, never its own runs: `--match "words"|"branch:task/*"` narrows, `--from vm-b:~/dev/app` hears another folder.
