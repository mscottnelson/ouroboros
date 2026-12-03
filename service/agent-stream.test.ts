// The chat's Everything view, service side: any live agent opens as a chat by its terminal, a turn's rows carry its
// thoughts and what each step ran, and a helper's own turns come on asking. Fake data.
import { expect, test } from "bun:test";
import { Compat, helperTurns } from "./compat.ts";
import { Conversation } from "../core/chat-log.js";

const term = (address: string, more: any = {}) => ({ address, state: "live", status: { app: "claude-code", state: "working" }, foreground: { pid: 1, name: "claude" }, labels: {}, ...more });
const compatWith = (terms: any[], rows: any[] = [], spaces: any[] = []) => {
  const c = new Compat() as any;
  c.terminalsOf = (a: string) => terms.find((k) => k.address === a) ?? null;
  c.terminalsAll = () => terms;
  c.agents = { cached: () => null, fresh: () => ({ sel: null, words: "", label: "", effort: "" }) };
  c.assistantPick = () => null;
  c.snapshot({ host: "mini", user: "me", machines: [], spaces, sections: [], rows });
  return c;
};

test("every live agent opens by its terminal: one with no task, a worker, a Guide; a plain shell doesn't", () => {
  const terms = [term("t3"), term("t7"), term("t9"), { address: "t11", state: "live", status: { app: "zsh" }, foreground: { pid: 2, name: "zsh" }, labels: {} },
    term("t12", { state: "exited" })];
  const spaces = [{ id: "sp1", name: "shop", folder: "/s", machine: null, assistant: "t9", assistantStatus: "working" }];
  const rows = [{ ref: "SHOP-1", slug: "s", id: 1, title: "Fix", section: "working", machine: null, folder: "/s", list: "s", kind: "repo", space: "sp1", worker: "t7", started: 1 }];
  const c = compatWith(terms, rows, spaces);
  expect(c.addrOf("t:t3")).toBe("t3");
  expect(c.addrOf("t:t7")).toBe("t7");
  expect(c.addrOf("t:t9")).toBe("t9");
  expect(c.addrOf("t:t11")).toBeNull();
  expect(c.addrOf("t:t12")).toBeNull();
  // the keys it had stay the ones that name it
  expect(c.addrOf("SHOP-1/worker")).toBe("t7");
  expect(c.trustWho("t9")).toEqual({ chat: "p:sp1" });
});

const reply = (s: number, content: any[], id = `m${s}`) => ({ type: "assistant", isSidechain: false, uuid: `u${s}`, timestamp: `2026-12-03T10:00:${String(s).padStart(2, "0")}.000Z`,
  message: { model: "claude-opus-5-5", id, role: "assistant", content } });
const recs = (ls: any[]) => ls.map((l, i) => ({ off: i * 100, kind: "J", data: JSON.stringify(l) }));

test("a turn's rows carry its thoughts, when each step ran and what it ran whole; the summary counts tool calls only", () => {
  const conv = new Conversation("claude");
  conv.feed(recs([
    { type: "user", isSidechain: false, uuid: "p", timestamp: "2026-12-03T10:00:00.000Z", message: { role: "user", content: "go" } },
    reply(4, [{ type: "thinking", thinking: "", signature: "x" }]),
    reply(5, [{ type: "tool_use", id: "toolu_1", name: "Bash", input: { command: "make test", description: "Run the tests" } }]),
    reply(6, [{ type: "tool_use", id: "toolu_2", name: "Agent", input: { description: "Review the diff" } }]),
  ]));
  const c = compatWith([term("t3")]);
  const chat = c.chat("t:t3", { conv, start: 0, machine: null, addr: "t3", kind: "claude", state: "ready" }, term("t3"));
  const a = chat.messages.find((m: any) => m.activity)!.activity!;
  expect(a.rows.map((r: any) => r.kind)).toEqual(["think", "run", "agent"]);
  expect(a.rows[0].text).toBe("Thought for 4s");
  expect(a.rows[1]).toMatchObject({ text: "Run the tests: make test", detail: "make test", at: Date.parse("2026-12-03T10:00:05.000Z") });
  expect(a.rows[2].helper).toBe("toolu_2");
  expect(a.steps).toBe(2);
  expect(a.summary).toBe("Ran a command, asked a helper");
});

test("a helper's own turns: its brief, then its steps and words in order", async () => {
  const conv = Object.assign(new Conversation("claude"), { side: true });
  const side = (l: any) => ({ ...l, isSidechain: true });
  conv.feed(recs([
    side({ type: "user", uuid: "p", timestamp: "2026-12-03T10:00:00.000Z", message: { role: "user", content: "Review the diff" } }),
    side(reply(2, [{ type: "tool_use", id: "toolu_x", name: "Bash", input: { command: "git diff main" } }])),
    side(reply(5, [{ type: "text", text: "No findings." }])),
  ]));
  const answer: any = await helperTurns({ helper: async (id: string) => (id === "toolu_2" ? conv : null) }, "toolu_2");
  expect(answer.helper.map((e: any) => e.who ?? e.step.kind)).toEqual(["brief", "run", "agent"]);
  expect(answer.helper[1].step.detail).toBe("git diff main");
  expect(await helperTurns({ helper: async () => null }, "x")).toEqual({ error: "Its own turns can't be read." });
});
