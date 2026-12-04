// 4.3: the Dreamers, a permanent stream at Okeanos's root. The service keeps it in the sidebar's shared data
// ("spaces-chat") and refuses to delete it or put it inside another stream; it lists six Guides, each an archetype
// extending `dreamer`. Fake hc; fake data.
import { expect, test, beforeAll, afterAll } from "bun:test";
import { mkdtempSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DREAMERS, DREAMER_GUIDES, DREAMERS_STAYS, withDreamers } from "../core/spaces.js";

const DIR = mkdtempSync(join(tmpdir(), "ouro-dream-"));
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
  const shared: Record<string, any> = { "spaces-chat": withDreamers({ sections: [{ id: "billing", name: "billing", spaces: ["inv"] }] }) };
  const compat: any = { host: "mini", shared: { value: (k: string) => shared[k], set: async (k: string, v: unknown) => { shared[k] = v; } } };
  return { hub: { terminals: new Map() } as any, compat, bar: () => shared["spaces-chat"] };
}
const dreamers = (bar: any) => bar.sections.find((s: any) => s.id === DREAMERS);

test("the Dreamers stream is kept at the top, the serving machine's, unnested, listing its six Guides", () => {
  const bar = withDreamers({ icons: { inv: "📦" }, sections: [{ id: "billing", name: "billing", spaces: ["inv"] }] });
  expect(bar.sections.map((s: any) => s.id)).toEqual([DREAMERS, "billing"]);
  expect(dreamers(bar)).toMatchObject({ name: "Dreamers", machine: null, spaces: [], guides: DREAMER_GUIDES });
  expect(bar.icons).toEqual({ inv: "📦" });
  expect(withDreamers(bar)).toBe(bar);   // already right: unchanged, so no write
  // nested or moved by another writer (the window's sidebar), or its Guides changed: put back
  const moved = { sections: [{ id: "billing", name: "billing", spaces: [] }, { ...dreamers(bar), parent: "billing", machine: "vm", guides: ["x"], spaces: ["sp1"] }] };
  expect(dreamers(withDreamers(moved))).toEqual({ id: DREAMERS, name: "Dreamers", machine: null, folded: false, spaces: ["sp1"], guides: DREAMER_GUIDES });
});

test("the Dreamers stream can't be deleted or put inside another stream; other streams can nest in it", async () => {
  const w = world();
  await expect(act(w.hub, { type: "section", op: "delete", id: `s:${DREAMERS}` }, w.compat)).rejects.toThrow(DREAMERS_STAYS);
  await expect(act(w.hub, { type: "section", op: "nest", id: `s:${DREAMERS}`, parent: "s:billing" }, w.compat)).rejects.toThrow(DREAMERS_STAYS);
  expect(dreamers(w.bar())).toBeTruthy();
  expect(dreamers(w.bar()).parent).toBeUndefined();
  expect(await act(w.hub, { type: "section", op: "nest", id: "s:billing", parent: `s:${DREAMERS}` }, w.compat)).toEqual({ ok: true });
  expect(await act(w.hub, { type: "section", op: "delete", id: "s:billing" }, w.compat)).toEqual({ ok: true });
});

test("its six Guides are archetypes/dreamer-*.md, each extending dreamer", () => {
  const dir = join(import.meta.dir, "..", "archetypes");
  const files = readdirSync(dir).filter((f) => /^dreamer-.+\.md$/.test(f)).map((f) => f.slice(0, -3)).sort();
  expect(files).toEqual([...DREAMER_GUIDES].sort());
  expect(DREAMER_GUIDES.length).toBe(6);
  for (const g of DREAMER_GUIDES) expect(readFileSync(join(dir, `${g}.md`), "utf8")).toMatch(/^---\n[\s\S]*^extends: dreamer$/m);
});

test("the service makes the Dreamers stream once Okeanos exists, and makes it again when another writer drops it", async () => {
  const { Model } = await import("./model.ts");
  const { IMPORTED } = await import("./carry-over.ts");
  const { HOME } = await import("./paths.ts");
  const hub: any = { terminals: new Map(), on: () => () => {}, call: async (method: string) => method === "machine.list" ? { machines: [] } : { value: null } };
  const m = new Model(hub, { put: () => {} } as any);
  const doc: Record<string, any> = { [IMPORTED]: [""], "chat.history.imported": [""], spaces: [] };
  (m as any).doc = () => doc;
  m.own = { ready: () => true, update: async (change) => Object.assign(doc, change(doc)) };
  await m.refresh();
  expect(doc.spaces.length).toBe(1);
  expect(dreamers(doc["spaces-chat"])).toBeTruthy();
  doc["spaces-chat"] = { sections: [{ id: "billing", name: "billing", spaces: [] }] };
  await m.refresh();
  expect(doc["spaces-chat"].sections.map((s: any) => s.id)).toEqual([DREAMERS, "billing"]);
  expect(doc.spaces[0].folder).toBe(HOME);
});
