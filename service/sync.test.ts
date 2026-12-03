import { expect, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, unlinkSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { Sync } from "./sync.ts";
import { pickFile } from "../core/host.js";
import { ARCHETYPE_FILE, archetypesDir, ARCHETYPES_LIST, ARCHETYPES_SH } from "../core/paths.js";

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
  const fakeHost: any = { serving: () => false, reachable: () => true, hubName: () => "mini", hostNode: { id: "n" },
    fromHost: () => () => null, toHost: () => () => null };
  const sync: any = new Sync({} as any, fakeHost as any, dirs);
  const wrote: string[] = [], removed: string[] = [], reads: string[] = [], broken: string[] = [];
  const fail = { first: false };   // the first archetype read fails (whichever comes first, so others come after it)
  sync.read = async (_on: string, rel: string) => {
    reads.push(rel);
    if (fail.first && rel.startsWith(A) && !broken.length) { broken.push(rel); throw new Error(`couldn't read ${rel} there`); }
    return rel in host ? host[rel] : null;
  };
  sync.write = async (_on: string, rel: string, text: string) => { host[rel] = text; wrote.push(rel); };
  sync.remove = async (_on: string, rel: string) => { delete host[rel]; removed.push(rel); };
  // the host's archetypes, each with its sha256, as ARCHETYPES_LIST prints them there
  sync.list = async () => new Map(Object.keys(host).filter((k) => k.startsWith(A)).map((k) => [k.slice(A.length), sha(host[k])]));
  const mine = (f: string) => (existsSync(join(dirs.archetypes, f)) ? readFileSync(join(dirs.archetypes, f), "utf8") : null);
  const put = (f: string, text: string) => writeFileSync(join(dirs.archetypes, f), text);
  const aside = (sub: string) => readdirSync(join(dirs.archetypes, ...(sub ? [sub] : []))).filter((f) => f !== ".deleted" && !ARCHETYPE_FILE.test(f));
  return { sync, host, wrote, removed, reads, broken, fail, mine, put, dirs, fakeHost, aside };
}

const A = ".config/ouroboros/archetypes/";
const sha = (t: string) => createHash("sha256").update(t).digest("hex");

test("every archetype of the person's goes both ways, the serving machine's winning", async () => {
  Sync.forget();
  const r = rig({ [`${A}from-host.md`]: "H1" });
  r.put("from-here.md", "M1");
  await r.sync.round();
  expect(r.sync.last.error).toBe(null);
  expect(r.mine("from-host.md")).toBe("H1");
  expect(r.host[`${A}from-here.md`]).toBe("M1");
  // then each side's own change goes over
  r.put("from-here.md", "M2");
  r.host[`${A}from-host.md`] = "H2";
  await r.sync.round();
  expect(r.host[`${A}from-here.md`]).toBe("M2");
  expect(r.mine("from-host.md")).toBe("H2");
  // a delete on either side goes to the other, and stays gone
  delete r.host[`${A}from-host.md`];
  await r.sync.round();
  expect(r.mine("from-host.md")).toBe(null);
  unlinkSync(join(r.dirs.archetypes, "from-here.md"));
  await r.sync.round();
  expect(r.removed).toEqual([`${A}from-here.md`]);
  await r.sync.round();
  expect([r.mine("from-here.md"), r.mine("from-host.md"), r.host[`${A}from-here.md`] ?? null]).toEqual([null, null, null]);
  // only archetype files by their names: nothing else in the folder, and nothing outside it
  r.put("notes.txt", "x");
  r.host[`${A}../escape.md`] = "x";
  await r.sync.round();
  expect(r.wrote.some((w) => w.includes("notes") || w.includes("escape"))).toBe(false);
  expect(existsSync(join(r.dirs.archetypes, "..", "escape.md"))).toBe(false);
});

test("a copy that loses is kept beside it, and a delete here can be undone", async () => {
  Sync.forget();
  const r = rig({ [`${A}both.md`]: "host's", [`${A}gone.md`]: "G" });
  r.put("both.md", "mine");
  await r.sync.round();
  expect(r.mine("both.md")).toBe("host's");   // first contact: the serving machine's
  const kept = r.aside("").filter((f) => f.startsWith(".both.md.conflict-"));
  expect(kept.length).toBe(1);
  expect(readFileSync(join(r.dirs.archetypes, kept[0]), "utf8")).toBe("mine");
  // both changed it: the host's, this one's kept
  r.put("both.md", "mine again");
  r.host[`${A}both.md`] = "host's again";
  await r.sync.round();
  expect(r.mine("both.md")).toBe("host's again");
  expect(r.aside("").filter((f) => f.startsWith(".both.md.conflict-")).map((f) => readFileSync(join(r.dirs.archetypes, f), "utf8")).sort()).toEqual(["mine", "mine again"]);
  // the host deleted one: here it goes into .deleted/, not away
  delete r.host[`${A}gone.md`];
  await r.sync.round();
  expect(r.mine("gone.md")).toBe(null);
  const del = r.aside(".deleted");
  expect(del.length).toBe(1);
  expect(del[0]).toMatch(/^gone\.md\.\d+$/);
  expect(readFileSync(join(r.dirs.archetypes, ".deleted", del[0]), "utf8")).toBe("G");
});

test("a new serving machine is a first contact: what it lacks is kept and copied there, never deleted here", async () => {
  Sync.forget();
  const r = rig({ [`${A}a.md`]: "A", [`${A}b.md`]: "B" });
  await r.sync.round();
  expect([r.mine("a.md"), r.mine("b.md")]).toEqual(["A", "B"]);
  // Serve from to a machine that has only a.md (the old host was out of reach, so nothing was copied)
  for (const k of Object.keys(r.host)) delete r.host[k];
  r.host[`${A}a.md`] = "A";
  r.fakeHost.hostNode = { id: "n2" };
  await r.sync.round();
  expect(r.sync.last.error).toBe(null);
  expect(r.mine("b.md")).toBe("B");
  expect(r.host[`${A}b.md`]).toBe("B");
  expect(r.removed).toEqual([]);
});

test("a host that lists none of many known archetypes is refused, not obeyed", async () => {
  Sync.forget();
  const r = rig({ [`${A}a.md`]: "A", [`${A}b.md`]: "B" });
  await r.sync.round();
  for (const k of Object.keys(r.host)) delete r.host[k];   // its folder emptied, or restored from an old backup
  await r.sync.round();
  expect([r.mine("a.md"), r.mine("b.md")]).toEqual(["A", "B"]);
  expect(r.sync.last.error).toContain("archetypes");
  expect(r.wrote.filter((w) => w.startsWith(A))).toEqual([]);   // nor are they pushed back over it before someone looks
});

test("a round costs one listing when nothing changed, and one unreadable file skips only itself", async () => {
  Sync.forget();
  const names = ["a.md", "b.md", "c.md"];
  const r = rig(Object.fromEntries(names.map((f) => [`${A}${f}`, f])));
  await r.sync.round();
  r.reads.length = 0;
  await r.sync.round();
  expect(r.reads.filter((x) => x.startsWith(A))).toEqual([]);
  for (const f of names) r.host[`${A}${f}`] = `${f} again`;
  r.fail.first = true;
  await r.sync.round();
  const bad = r.broken[0].slice(A.length);
  for (const f of names) expect(r.mine(f)).toBe(f === bad ? f : `${f} again`);
  expect(r.sync.last.error).toContain(bad);
  r.fail.first = false;
  await r.sync.round();
  expect(r.mine(bad)).toBe(`${bad} again`);
  expect(r.sync.last.error).toBe(null);
});

test("the listing there gives each archetype's name and sha256", () => {
  const dir = mkdtempSync(join(tmpdir(), "shep-sync-ls-"));
  mkdirSync(join(dir, "ouroboros", "archetypes"), { recursive: true });
  writeFileSync(join(dir, "ouroboros", "archetypes", "one.md"), "x\n");
  writeFileSync(join(dir, "ouroboros", "archetypes", "notes.txt"), "y\n");
  const p = Bun.spawnSync(["sh", "-c", ARCHETYPES_LIST], { env: { HOME: dir, XDG_CONFIG_HOME: dir, PATH: "/usr/bin:/bin" } });
  expect(p.exitCode).toBe(0);
  expect(p.stdout.toString()).toBe(`${sha("x\n")} one.md\n`);
  const none = Bun.spawnSync(["sh", "-c", ARCHETYPES_LIST], { env: { HOME: dir, XDG_CONFIG_HOME: join(dir, "nowhere"), PATH: "/usr/bin:/bin" } });
  expect([none.exitCode, none.stdout.toString()]).toEqual([0, ""]);
});

test("the role templates sync as before, from the folder it is given", async () => {
  Sync.forget();
  const r = rig({ ".config/herdr-core/templates/worker.md": "host worker" });
  await r.sync.round();
  await r.sync.round();
  expect(readFileSync(join(r.dirs.templates, "worker.md"), "utf8")).toBe("host worker");
});
