import { expect, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { Sync } from "./sync.ts";
import { pickFile } from "../core/host.js";
import { archetypesDir, ARCHETYPES_SH } from "../core/paths.js";

test("one file's three-way pick: each side's own change goes over, the host's when both changed, a delete goes too", () => {
  // never synced yet: the host's copy, else this machine's
  expect(pickFile(undefined, "mine", "host", false)).toBe("host");
  expect(pickFile(undefined, "mine", null, false)).toBe("mine");
  expect(pickFile(undefined, null, "host", false)).toBe("host");
  // since they were last the same
  expect(pickFile("b", "b", "b", true)).toBe("b");
  expect(pickFile("b", "mine", "b", true)).toBe("mine");
  expect(pickFile("b", "b", "host", true)).toBe("host");
  expect(pickFile("b", "mine", "host", true)).toBe("host");
  expect(pickFile("b", null, "b", true)).toBe(null);     // deleted here: goes there too
  expect(pickFile("b", "b", null, true)).toBe(null);     // deleted on the host: goes here too
  expect(pickFile("b", null, "host", true)).toBe("host"); // an edit outlives the other side's delete
  expect(pickFile("b", "mine", null, true)).toBe("mine");
});

test("the archetypes' folder on any machine, as herdr-core's templates follow XDG_CONFIG_HOME", () => {
  expect(archetypesDir("/h")).toBe("/h/.config/ouroboros/archetypes");
  expect(archetypesDir("/h", { XDG_CONFIG_HOME: "/x/" })).toBe("/x/ouroboros/archetypes");
  expect(archetypesDir("/h", { XDG_CONFIG_HOME: "rel" })).toBe("/h/.config/ouroboros/archetypes");
  expect(ARCHETYPES_SH).toContain('SHEP_ARCHETYPES="$HOME/.config/ouroboros/archetypes"');
});

/** A Sync between this machine (throwaway folders) and a host whose files are a map; what it writes there is recorded. */
function rig(host: Record<string, string>) {
  const dir = mkdtempSync(join(tmpdir(), "shep-sync-"));
  const dirs = { templates: join(dir, "templates"), archetypes: join(dir, "archetypes") };
  mkdirSync(dirs.templates);
  mkdirSync(dirs.archetypes);
  const fakeHost = { serving: () => false, reachable: () => true, hubName: () => "mini", hostNode: { id: "n" },
    fromHost: () => () => null, toHost: () => () => null };
  const sync: any = new Sync({} as any, fakeHost as any, dirs);
  const wrote: string[] = [];
  const removed: string[] = [];
  sync.read = async (_on: string, rel: string) => (rel in host ? host[rel] : null);
  sync.write = async (_on: string, rel: string, text: string) => { host[rel] = text; wrote.push(rel); };
  sync.remove = async (_on: string, rel: string) => { delete host[rel]; removed.push(rel); };
  sync.list = async () => Object.keys(host).filter((k) => k.startsWith(".config/ouroboros/archetypes/")).map((k) => k.split("/").pop());
  const mine = (f: string) => (existsSync(join(dirs.archetypes, f)) ? readFileSync(join(dirs.archetypes, f), "utf8") : null);
  const put = (f: string, text: string) => writeFileSync(join(dirs.archetypes, f), text);
  return { sync, host, wrote, removed, mine, put, dirs };
}

const A = ".config/ouroboros/archetypes/";

test("every archetype of the person's goes both ways, the serving machine's winning", async () => {
  Sync.forget();
  const r = rig({ [`${A}from-host.md`]: "H1", [`${A}both.md`]: "host's" });
  r.put("from-here.md", "M1");
  r.put("both.md", "mine");
  await r.sync.round();
  expect(r.sync.last.error).toBe(null);
  expect(r.mine("from-host.md")).toBe("H1");
  expect(r.host[`${A}from-here.md`]).toBe("M1");
  expect(r.mine("both.md")).toBe("host's");   // the first round: the host's copy is the truth
  // then each side's own change goes over
  r.put("from-here.md", "M2");
  r.host[`${A}from-host.md`] = "H2";
  await r.sync.round();
  expect(r.host[`${A}from-here.md`]).toBe("M2");
  expect(r.mine("from-host.md")).toBe("H2");
  // both changed one: the host's
  r.put("both.md", "mine again");
  r.host[`${A}both.md`] = "host's again";
  await r.sync.round();
  expect(r.mine("both.md")).toBe("host's again");
  // a delete on either side goes to the other, and stays gone
  delete r.host[`${A}from-host.md`];
  await r.sync.round();
  expect(r.mine("from-host.md")).toBe(null);
  const { unlinkSync } = await import("node:fs");
  unlinkSync(join(r.dirs.archetypes, "from-here.md"));
  await r.sync.round();
  expect(r.removed).toEqual([`${A}from-here.md`]);
  await r.sync.round();
  expect([r.mine("from-here.md"), r.mine("from-host.md"), r.host[`${A}from-here.md`] ?? null]).toEqual([null, null, null]);
  // only archetype files by their names: nothing else in the folder, and nothing outside it
  r.put("notes.txt", "x");
  r.host[`${A}../escape.md`] = "x";
  r.sync.list = async () => ["../escape.md", "both.md"];
  await r.sync.round();
  expect(r.wrote.some((w) => w.includes("notes") || w.includes("escape"))).toBe(false);
  expect(existsSync(join(r.dirs.archetypes, "..", "escape.md"))).toBe(false);
});

test("the role templates sync as before, from the folder it is given", async () => {
  Sync.forget();
  const r = rig({ ".config/herdr-core/templates/worker.md": "host worker" });
  await r.sync.round();
  await r.sync.round();
  expect(readFileSync(join(r.dirs.templates, "worker.md"), "utf8")).toBe("host worker");
});
