---
id: news-main-red
when: ["event=\"main-red\"", "event=\"systemic\""]
---
Always tell the person in a line or two. `main-red`: the base went red after merges; unless one is at work, add one small fix-forward task at once (what broke and where, stay inside it, never force-push) and say so. `systemic`: one check fails several tasks; their fixes wait for a green base and dropped pull requests rejoin the merge queue by themselves, so don't `fix` them. `systemic-over` says the hold ended.
