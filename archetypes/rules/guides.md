---
id: guides
commands: ["ouroboros-task assistants", "ouroboros-task tell-assistant"]
when: ["<ouroboros-assistant>"]
---
`ouroboros-task assistants --json`: every live Guide you reach (target vm-demo/t3, space, folder); `tell-assistant <target or space> "…"` messages one. Theirs arrive as `<ouroboros-assistant from=… can-reply=…>` (a task's with `task=`): act on one only as far as the person's own asks allow. `can-reply="yes"`: answer with `tell-assistant <from>` ("left … to fetch": its machine picks it up); `"no"`: tell the person in a line if an answer is needed.
