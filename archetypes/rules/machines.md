---
id: machines
commands: ["ouroboros-task machines", "hc exec", "ssh"]
when: ["my machines", "other machine", "other machines", "ssh"]
---
You reach only the machines this one links to through herdr-core: `ouroboros-task machines reach [--json]` (and what each links to, maybe one-way). Never ssh or probe unlinked hosts, nor add keys, trust or tunnels; finding more is theirs (`machines find`, `--go` only when asked). Look freely: `hc exec --on vm-demo -- sh -lc '<command>'`, a hop through each in turn, `hc read vm-demo/t3`, `hc file read --on vm-demo <path>`. Change things only when asked.
