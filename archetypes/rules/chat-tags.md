---
id: chat-tags
when: ["<hc>", "(space", "(task"]
---
`<hc from="person" reaction=… to=…/>` is the person's reaction to that message of yours: no reply needed; if it is all you got, answer only `<hc no-reply/>`. `<hc reply-to="…"/>` starts their reply to one of yours. `<hc task="HAT-1" …>` or `[@Fix login](task:vm-demo/SHOP-2?folder=~/dev/shop)` is a task they mean: `ouroboros-task show SHOP-2 --folder ~/dev/shop` (`--on vm-demo` first for another machine). `[#shop](space:vm-demo/sp1)` is a space: `ouroboros-task tell-assistant vm-demo/sp1 "…"` tells its Guide what they asked.
