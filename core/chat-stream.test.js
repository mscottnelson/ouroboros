import { expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { LOG, Conversation, records, summary } from "./chat-log.js";
import { ChatReader } from "./chat-reader.js";

// The chat's Steps view: an agent's process as it happens. Thinking, each tool step with what it ran, and its
// in-process helpers' own turns, in order with its messages.

const lines = (ls) => ls.map((l) => JSON.stringify(l)).join("\n") + "\n";
async function read(ls, kind = "claude") {
  const dir = mkdtempSync(join(tmpdir(), "chat-stream-"));
  const f = join(dir, "log.jsonl");
  writeFileSync(f, lines(ls));
  const p = Bun.spawn(["sh", "-c", LOG, "log", "tail", f, "0"], { stdout: "pipe", stderr: "ignore" });
  const out = await new Response(p.stdout).text();
  rmSync(dir, { recursive: true });
  const c = new Conversation(kind);
  c.feed(records(out).records);
  return c;
}
let n = 0;
const ts = (s) => `2026-12-03T10:00:${String(s).padStart(2, "0")}.000Z`;
const reply = (s, content, more = {}) => ({ parentUuid: null, isSidechain: false,
  message: { model: "claude-opus-5-5", id: `m${n}`, type: "message", role: "assistant", content },
  ...more, type: "assistant", uuid: `u${n++}`, timestamp: ts(s) });
const person = (s, content) => ({ parentUuid: null, isSidechain: false, type: "user", message: { role: "user", content }, uuid: `p${n++}`, timestamp: ts(s) });
const result = (s, id, content) => ({ parentUuid: null, isSidechain: false, type: "user", message: { role: "user", content: [{ type: "tool_result", tool_use_id: id, content }] }, uuid: `r${n++}`, timestamp: ts(s) });
const THINKING = "CAQSjA4KEAgTGAI4AUIIdGhpbmtpbmcSDM9K0ZnYDV50j17EHBoM";
const thinking = (words) => ({ type: "thinking", thinking: words, signature: THINKING });
const bash = (id, command, description) => ({ type: "tool_use", id, name: "Bash", input: { command, ...(description ? { description } : {}) } });
const steps = (c) => c.items.filter((x) => x.kind === "tools").flatMap((x) => x.steps);

test("thinking is a step of its own, in order with the calls, and how long it took", async () => {
  const c = await read([
    person(0, "check the build"),
    reply(5, [thinking("")]),
    reply(6, [bash("toolu_1", "make build")]),
    result(9, "toolu_1", "ok"),
    reply(12, [thinking("")]),
    reply(13, [bash("toolu_2", "make test")]),
  ]);
  expect(steps(c).map((s) => [s.kind, s.line])).toEqual([
    ["think", "Thought for 5s"], ["run", "Ran make build"], ["think", "Thought for 3s"], ["run", "Ran make test"],
  ]);
  // one folded row for the turn, as before: a thought is no tool step
  expect(c.items.filter((x) => x.kind === "tools").length).toBe(1);
  expect(summary(steps(c))).toBe("Ran 2 commands");
});

test("thinking the log keeps the words of is a step with its words; real words never become a message", async () => {
  const c = await read([person(0, "hi"), reply(2, [thinking("The person greets me; a short answer will do.")], { thinkingDisplay: "summarized" })]);
  const t = steps(c)[0];
  expect(t.kind).toBe("think");
  expect(t.text).toBe("The person greets me; a short answer will do.");
  expect(c.items.filter((x) => x.kind === "agent")).toEqual([]);
  expect(c.doing).toBe("Thinking");
});

test("a turn of only thinking makes no row of its own that the summary counts", async () => {
  const c = await read([person(0, "hi"), reply(1, [thinking("")]), reply(2, [{ type: "text", text: "Hello." }])]);
  const row = c.items.find((x) => x.kind === "tools");
  expect(row.steps.map((s) => s.kind)).toEqual(["think"]);
  expect(summary(row.steps)).toBe("Thought");
});

test("each step keeps what it ran in full and when", async () => {
  const long = "git log --oneline main..HEAD && " + "x".repeat(700);
  const c = await read([person(0, "go"), reply(3, [bash("toolu_1", long, "List commits"), { type: "tool_use", id: "toolu_2", name: "Read", input: { file_path: "/a/b/c/d.ts" } }])]);
  const [a, b] = steps(c);
  expect(a.detail).toBe(long.slice(0, 599) + "…");
  expect(a.at).toBe(Date.parse(ts(3)));
  expect(b.detail).toBe("/a/b/c/d.ts");
});

test("Codex's reasoning summary is a thought with its words; an empty one a thought without", async () => {
  const cx = (p, s = 1) => ({ timestamp: ts(s), type: "response_item", payload: p });
  const c = await read([
    cx({ type: "message", role: "user", content: [{ type: "input_text", text: "fix it" }] }, 0),
    cx({ type: "reasoning", id: "rs_1", summary: [{ type: "summary_text", text: "**Looking at the test**\n\nIt fails on a path." }], encrypted_content: "gAAAA" + "z".repeat(5000) }, 4),
    cx({ type: "function_call", name: "exec_command", call_id: "c1", arguments: JSON.stringify({ cmd: "bun test" }) }, 5),
    cx({ type: "reasoning", id: "rs_2", summary: [], encrypted_content: "gAAAA" }, 7),
  ], "codex");
  expect(steps(c).map((s) => [s.kind, s.text ?? null])).toEqual([
    ["think", "**Looking at the test**\n\nIt fails on a path."], ["run", null], ["think", null],
  ]);
});

test("a helper's own turns are read from its transcript beside the session log", async () => {
  const dir = mkdtempSync(join(tmpdir(), "chat-helper-"));
  const sid = "11111111-2222-3333-4444-555555555555";
  const log = join(dir, `${sid}.jsonl`);
  writeFileSync(log, lines([
    person(0, "review it"),
    reply(1, [{ type: "tool_use", id: "toolu_h", name: "Agent", input: { description: "Review the diff", prompt: "Review" } }]),
  ]));
  mkdirSync(join(dir, sid, "subagents"), { recursive: true });
  const side = (l) => ({ ...l, isSidechain: true, agentId: "a1" });
  writeFileSync(join(dir, sid, "subagents", "agent-a1.jsonl"), lines([
    side(person(1, "Review")),
    side(reply(2, [thinking("")])),
    side(reply(3, [bash("toolu_x", "git diff main")])),
    side(result(4, "toolu_x", "diff --git a/x b/x")),
    side(reply(6, [{ type: "text", text: "No findings." }])),
  ]));
  writeFileSync(join(dir, sid, "subagents", "agent-a1.meta.json"), JSON.stringify({ description: "Review the diff", toolUseId: "toolu_h" }));
  const io = { sh: async (script, args) => {
    const p = Bun.spawn(["sh", "-c", script, ...args], { stdout: "pipe", stderr: "ignore" });
    return { code: 0, stdout: await new Response(p.stdout).text() };
  } };
  const r = new ChatReader(io, "t1").fixed(log, "claude");
  await r.pull();
  const h = await r.helper("toolu_h");
  rmSync(dir, { recursive: true });
  expect(h.items.filter((x) => x.kind === "tools").flatMap((x) => x.steps).map((s) => s.kind)).toEqual(["think", "run"]);
  expect(h.items.filter((x) => x.kind === "agent").map((x) => x.text)).toEqual(["No findings."]);
  // the brief it was given is its first message, not the parent's
  expect(h.items.find((x) => x.kind === "user")?.text).toBe("Review");
});

test("no transcript for that call: nothing, not an error", async () => {
  const io = { sh: async () => ({ code: 0, stdout: "" }) };
  const r = new ChatReader(io, "t1").fixed("/nowhere/x.jsonl", "claude");
  expect(await r.helper("toolu_none")).toBeNull();
});

test("two looks at a helper at once feed its lines once; a line still being written waits", async () => {
  const dir = mkdtempSync(join(tmpdir(), "chat-helper2-"));
  const sid = "aaaaaaaa-2222-3333-4444-555555555555";
  const log = join(dir, `${sid}.jsonl`);
  writeFileSync(log, lines([person(0, "go")]));
  mkdirSync(join(dir, sid, "subagents"), { recursive: true });
  const side = (l) => ({ ...l, isSidechain: true });
  const t = join(dir, sid, "subagents", "agent-b1.jsonl");
  const done = lines([side(person(1, "Look")), side(reply(2, [bash("toolu_y", "ls")]))]);
  const next = JSON.stringify(side(reply(3, [bash("toolu_z", "pwd")])));
  writeFileSync(t, done + next.slice(0, 40));
  writeFileSync(join(dir, sid, "subagents", "agent-b1.meta.json"), JSON.stringify({ toolUseId: "toolu_b" }));
  const io = { sh: async (script, args) => {
    const p = Bun.spawn(["sh", "-c", script, ...args], { stdout: "pipe", stderr: "ignore" });
    return { code: 0, stdout: await new Response(p.stdout).text() };
  } };
  const r = new ChatReader(io, "t1").fixed(log, "claude");
  await r.pull();
  const [a, b] = await Promise.all([r.helper("toolu_b"), r.helper("toolu_b")]);
  expect(a).toBe(b);
  expect(steps(a).map((s) => s.line)).toEqual(["Ran ls"]);
  writeFileSync(t, done + next + "\n");
  const c = await r.helper("toolu_b");
  rmSync(dir, { recursive: true });
  expect(steps(c).map((s) => s.line)).toEqual(["Ran ls", "Ran pwd"]);
});
