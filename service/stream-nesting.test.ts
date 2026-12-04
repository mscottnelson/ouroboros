// 4.1: streams nest. A stream's parent is kept in the sidebar's shared data ("spaces-chat"), so nesting a stream or
// moving a space between streams persists there and reaches every linked machine. Fake hc and herdr-core; fake data.
import { expect, test, beforeAll, afterAll } from "bun:test";
import { mkdtempSync, mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { Compat } from "./compat.ts";
import { relocate, renamer } from "../core/host.js";

const DIR = mkdtempSync(join(tmpdir(), "ouro-nest-"));
mkdirSync(join(DIR, "bin"));
writeFileSync(join(DIR, "bin", "hc"), "#!/bin/sh\nexit 0\n", { mode: 0o755 });
let act: typeof import("./actions.ts").act;
const was = process.env.OUROBOROS_HC;
beforeAll(async () => {
  process.env.OUROBOROS_HC = join(DIR, "bin", "hc");
  ({ act } = await import("./actions.ts"));
});
afterAll(() => { if (was === undefined) delete process.env.OUROBOROS_HC; else process.env.OUROBOROS_HC = was; });

function world() {
  const shared: Record<string, any> = {
    "spaces-chat": { icons: {}, sections: [
      { id: "billing", name: "billing", spaces: ["inv"] },
      { id: "ledgers", name: "ledgers", spaces: ["ledger"] },
      { id: "home", name: "home", spaces: ["dots"] },
    ] },
  };
  const compat: any = { host: "mini", shared: { value: (k: string) => shared[k], set: async (k: string, v: unknown) => { shared[k] = v; } } };
  return { hub: { terminals: new Map() } as any, compat, bar: () => shared["spaces-chat"], shared };
}
const parents = (bar: any) => Object.fromEntries(bar.sections.map((s: any) => [s.id, s.parent ?? null]));

test("a stream nests under another of its machine, and back to the top; never under itself or its own child", async () => {
  const w = world();
  expect(await act(w.hub, { type: "section", op: "nest", id: "s:ledgers", parent: "s:billing" }, w.compat)).toEqual({ ok: true });
  expect(parents(w.bar())).toEqual({ billing: null, ledgers: "billing", home: null });
  await expect(act(w.hub, { type: "section", op: "nest", id: "s:billing", parent: "s:ledgers" }, w.compat)).rejects.toThrow("can't go inside");
  await expect(act(w.hub, { type: "section", op: "nest", id: "s:billing", parent: "s:billing" }, w.compat)).rejects.toThrow("can't go inside");
  await act(w.hub, { type: "section", op: "nest", id: "s:ledgers", parent: null }, w.compat);
  expect(parents(w.bar())).toEqual({ billing: null, ledgers: null, home: null });
  // a new stream may start inside one
  const made: any = await act(w.hub, { type: "section", op: "new", name: "ops", parent: "s:billing" }, w.compat);
  expect(w.bar().sections.find((s: any) => `s:${s.id}` === made.id).parent).toBe("billing");
});

test("removing a stream moves its child streams up to its parent; Undo puts them back", async () => {
  const w = world();
  await act(w.hub, { type: "section", op: "nest", id: "s:billing", parent: "s:home" }, w.compat);
  await act(w.hub, { type: "section", op: "nest", id: "s:ledgers", parent: "s:billing" }, w.compat);
  await act(w.hub, { type: "section", op: "delete", id: "s:billing" }, w.compat);
  expect(parents(w.bar())).toEqual({ ledgers: "home", home: null });
  await act(w.hub, { type: "section", op: "restore" }, w.compat);
  expect(parents(w.bar())).toEqual({ billing: "home", ledgers: "billing", home: null });
});

test("moving a space between streams persists in the shared data and syncs to another machine with its nesting", async () => {
  const w = world();
  await act(w.hub, { type: "section", op: "nest", id: "s:ledgers", parent: "s:billing" }, w.compat);
  await act(w.hub, { type: "move", id: "inv", to: "s:ledgers" }, w.compat);
  expect(w.bar().sections.map((s: any) => [s.id, s.spaces])).toEqual([["billing", []], ["ledgers", ["ledger", "inv"]], ["home", ["dots"]]]);
  // the same data as the Mac mini (linked as "laptop") stores it: this computer's streams, nesting and spaces kept
  const there = relocate("spaces-chat", w.bar(), renamer({ id: "L", links: { mini: "M" } }, { id: "M", links: { laptop: "L" } }));
  expect(there.sections.map((s: any) => [s.id, s.machine, s.parent ?? null, s.spaces])).toEqual([
    ["billing", "laptop", null, []], ["ledgers", "laptop", "billing", ["laptop/ledger", "laptop/inv"]], ["home", "laptop", null, ["laptop/dots"]]]);
  // and the app's snapshot names the parent as it names the stream
  const snap = (new Compat() as any).snapshot({ host: "mini", user: "me", machines: [], spaces: [], sections: w.bar().sections, rows: [] });
  expect(snap.sections.find((s: any) => s.id === "s:ledgers").parent).toBe("s:billing");
});
