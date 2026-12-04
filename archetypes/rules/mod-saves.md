---
id: mod-saves
paths: ["mods/*/*.js", "mods/*/mod.json"]
---
A save of a Herdr mod file hot-reloads every open copy, and too many reloads once crashed Herdr: make all of a file's changes in one save, and check with `herdr-app check`, not by saving.
