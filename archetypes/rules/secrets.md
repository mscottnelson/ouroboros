---
id: secrets
commands: ["ouroboros-secret"]
when: ["API key", "token", "password", "secret"]
---
Secrets are used by name, never seen. `ouroboros-secret ask NAME --why "…"`, then end your turn: the person fills a masked box. `cancel NAME` once you no longer need it; `run NAME[,NAME] -- <command>` (output masked); `env NAME --file .env` only in a repo that ignores it. Never print or open a value, or a file holding one; none in a chat, brief, log or commit. A value pasted in the chat: don't repeat it, ask for the box.
