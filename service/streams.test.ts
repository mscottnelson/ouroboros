// Fleet's agent count: every live agent herdr-core holds, measured from its terminals, never task rows.
import { expect, test } from "bun:test";
import { liveAgents } from "./streams.ts";

const term = (address: string, state: string | null, extra: Record<string, unknown> = {}) => ({
  address, state: "live", labels: {}, argv: [], cwd: "/", created_ms: 0, cols: 80, rows: 24,
  foreground: { name: "claude", argv: ["claude"] }, ...(state ? { status: { state } } : {}), ...extra,
});

const spaces = [{ id: "sp1", assistant: "t2" }, { id: "vm/sp9", assistant: "vm/t4" }];
const rows = [{ slug: "Code-shop", id: 3, ref: "SHOP-3", machine: null }, { slug: "Code-web", id: 1, ref: "WEB-1", machine: "vm" }];
const tasks = [{ id: "SHOP-3", place: "sp1" }];

test("guides, workers, helpers and their sub-agents, each where it belongs", () => {
  const got = liveAgents([
    term("t2", "done", { labels: { "ouroboros.role": "coordinator" } }),
    term("t5", "working", { status: { state: "working", msg: "Writing tests" }, status_ms: 1000, parent: "t2", labels: { "ouroboros.role": "worker", "ouroboros.task": "Code-shop#3" } }),
    term("t6", "blocked", { parent: "t5", labels: { "ouroboros.role": "reviewer", "ouroboros.task": "Code-shop#3" } }),
    term("t7", "working", { parent: "t6" }),
    term("vm/t4", "idle"),
    term("vm/t8", "error", { parent: "t4", labels: { "ouroboros.task": "Code-web#1" } }),
  ] as any, { spaces, rows, tasks });
  expect(got).toEqual([
    { address: "t2", machine: null, state: "idle", cli: "claude", role: "guide", place: "sp1" },
    { address: "t5", machine: null, state: "working", cli: "claude", since: 1000, line: "Writing tests", role: "worker", parent: "t2", task: "SHOP-3", place: "sp1" },
    { address: "t6", machine: null, state: "blocked", cli: "claude", role: "helper", parent: "t5", task: "SHOP-3", place: "sp1" },
    { address: "t7", machine: null, state: "working", cli: "claude", role: "helper", parent: "t6", task: "SHOP-3", place: "sp1" },
    { address: "vm/t4", machine: "vm", state: "idle", cli: "claude", role: "guide", place: "vm/sp9" },
    { address: "vm/t8", machine: "vm", state: "stalled", cli: "claude", role: "worker", parent: "vm/t4", task: "vm:WEB-1", place: "vm/sp9" },
  ]);
});

test("only live agents count: no plain shells, finished terminals or terminals with no agent status", () => {
  const got = liveAgents([
    term("t1", null, { foreground: { name: "zsh", argv: ["zsh"] } }),
    term("t3", "done", { foreground: { name: "zsh", argv: ["-zsh"] } }),
    term("t9", "working", { state: "finished" }),
    term("t10", "working", { foreground: { name: "fish", argv: ["fish", "-ic", "claude"] } }),
    term("t11", "working", { name: "notes" }),
    term("t12", null, { status: { state: "done", app: "claude-code" }, foreground: { name: "2.1.335", argv: ["claude"] } }),
  ] as any, { spaces: [], rows: [], tasks: [] });
  expect(got).toEqual([
    { address: "t10", machine: null, state: "working", role: "agent" },
    { address: "t11", machine: null, state: "working", cli: "claude", role: "agent", name: "notes" },
    { address: "t12", machine: null, state: "idle", cli: "claude", role: "agent" },
  ]);
});
