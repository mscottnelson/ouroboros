---
id: task-settings
commands: ["ouroboros-task add", "ouroboros-task edit"]
---
Only for the person's wish about one task: `--set review=on|off`, `review.rounds=1..10`, `review.mustFix=blocker|major|minor`, `merge="on its own"|"after checks"|"ask me first"`, `proof=on|off` (`key=` goes back to their setting). Only when they ask: `--agent`, `--model`, `--effort`, `--speed`, `--permission`; for its review `--reviewer` (`claude,codex`: each must pass), `--reviewer-model`, `-effort`, `-speed`. Never change the settings themselves unasked.
