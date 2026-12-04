---
id: live-session
commands: ["hc server", "hc update", "kill", "pkill", "systemctl"]
---
Never stop, restart, update or reconfigure the live herdr-core or Ouroboros. A test names a throwaway session on every command (`HC_SESSION=<throwaway> hc …`; an `export` is gone by the next call) and uses a throwaway HOME. If the live one really needs it, ask the person.
