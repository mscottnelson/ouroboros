---
id: secrets
commands: ["ouroboros-secret"]
when: ["api key", "token", "password"]
---
Secrets are used by name, never seen: `ouroboros-secret ask NAME --why "…"` puts a masked box in the chat (end your turn); `cancel NAME` once it's no longer needed; `run NAME -- <command>` gives it to that command only; `env NAME --file .env` only if git ignores it. A worker asks for its own: don't start one just to ask. Never print, echo or open a value, nor put one in a chat, brief, title, artifact, log or git; one pasted in the chat: don't repeat it, point to the masked box.
