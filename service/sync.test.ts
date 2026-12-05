import { expect, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, unlinkSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { Sync } from "./sync.ts";
import { HOME, where } from "./paths.ts";
import { pickFile } from "../core/host.js";
import { ARCHETYPE_FILE, archetypesDir, ARCHETYPES_LIST, ARCHETYPES_SH, listingOf } from "../core/paths.js";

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
  const dirs = { templates: join(dir, "templates"), archetypes: join(dir, "archetypes"), record: join(dir, "installed.json"), holds: [join(dir, "sync-hold")] };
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
  sync.list = async (_on: string, spec: { rel: string }) => new Map(Object.keys(host).filter((k) => k.startsWith(`${spec.rel}/`) && !k.slice(spec.rel.length + 1).includes("/")).map((k) => [k.slice(spec.rel.length + 1), sha(host[k])]));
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
  // two losses in one millisecond (a fast runner): each still kept
  const now = Date.now;
  Date.now = () => 1;
  try { await losing(); } finally { Date.now = now; }
});

async function losing() {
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
}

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

const T = ".config/herdr-core/templates/";
const kids = (dir: string, re: RegExp) => readdirSync(dir).filter((f) => re.test(f));

test("the role templates follow the archetypes' rules: the serving machine wins, the losing copy is kept beside it", async () => {
  Sync.forget();
  const r = rig({ [`${T}worker.md`]: "host worker", [`${T}reviewer.md`]: "host reviewer" });
  writeFileSync(join(r.dirs.templates, "worker.md"), "my worker");
  writeFileSync(join(r.dirs.templates, "assistant.md"), "my assistant");
  await r.sync.round();
  expect(r.sync.last.error).toBe(null);
  const t = (f: string) => (existsSync(join(r.dirs.templates, f)) ? readFileSync(join(r.dirs.templates, f), "utf8") : null);
  expect([t("worker.md"), t("reviewer.md")]).toEqual(["host worker", "host reviewer"]);   // first contact: the host's
  expect(r.host[`${T}assistant.md`]).toBe("my assistant");                               // what only this side has goes over
  const kept = kids(r.dirs.templates, /^\.worker\.md\.conflict-\d+$/);
  expect(kept.length).toBe(1);
  expect(readFileSync(join(r.dirs.templates, kept[0]), "utf8")).toBe("my worker");        // the person's edit is not lost
  // then each side's own change goes over; both changed one: the host's, this one's kept
  writeFileSync(join(r.dirs.templates, "reviewer.md"), "my reviewer 2");
  r.host[`${T}assistant.md`] = "host assistant 2";
  writeFileSync(join(r.dirs.templates, "worker.md"), "my worker 2");
  r.host[`${T}worker.md`] = "host worker 2";
  await r.sync.round();
  expect(r.host[`${T}reviewer.md`]).toBe("my reviewer 2");
  expect(t("assistant.md")).toBe("host assistant 2");
  expect(t("worker.md")).toBe("host worker 2");
  expect(kids(r.dirs.templates, /^\.worker\.md\.conflict-/).map((f) => readFileSync(join(r.dirs.templates, f), "utf8")).sort()).toEqual(["my worker", "my worker 2"]);
});

test("a role template deleted on either side comes back from the other: every install needs them", async () => {
  Sync.forget();
  const r = rig({ [`${T}assistant.md`]: "A", [`${T}worker.md`]: "W", [`${T}reviewer.md`]: "R" });
  await r.sync.round();
  const t = (f: string) => join(r.dirs.templates, f);
  unlinkSync(t("assistant.md"));          // deleted here
  delete r.host[`${T}worker.md`];         // deleted on the host
  await r.sync.round();
  expect(readFileSync(t("assistant.md"), "utf8")).toBe("A");
  expect(readFileSync(t("worker.md"), "utf8")).toBe("W");
  expect(r.host[`${T}worker.md`]).toBe("W");
  expect(r.removed).toEqual([]);
  expect(existsSync(join(r.dirs.templates, ".deleted"))).toBe(false);
  // and it stays so: nothing new to do next round
  r.wrote.length = 0;
  await r.sync.round();
  expect(r.wrote).toEqual([]);
});

test("the base the role files were once kept in (a flat name -> text map) is carried over, not reset: a fresh install here reaches the host", async () => {
  Sync.forget();
  const r = rig({ [`${T}worker.md`]: "V1", [`${T}reviewer.md`]: "R" });
  writeFileSync(join(r.dirs.templates, "worker.md"), "V2");
  const base: any = { templates: { "worker.md": "V1", "reviewer.md": null } };
  const spec = r.sync.folders().find((x: any) => x.key === "templates");
  expect(await r.sync.folder("mini", base, spec)).toBe(null);
  expect(r.host[`${T}worker.md`]).toBe("V2");
  expect(readFileSync(join(r.dirs.templates, "worker.md"), "utf8")).toBe("V2");
  expect(readFileSync(join(r.dirs.templates, "reviewer.md"), "utf8")).toBe("R");   // the null entry was dropped, not kept
  expect(kids(r.dirs.templates, /conflict/)).toEqual([]);
});

test("only the role files' old base is migrated: a flat archetypes base is a first contact, nothing set aside", async () => {
  Sync.forget();
  const r = rig({});
  r.put("a.md", "A");
  const spec = r.sync.folders().find((x: any) => x.key === "archetypes");
  const base: any = { archetypes: { "a.md": "A" } };
  expect(await r.sync.folder("mini", base, spec)).toBe(null);
  expect(r.mine("a.md")).toBe("A");
  expect(r.host[`${A}a.md`]).toBe("A");
  expect(existsSync(join(r.dirs.archetypes, ".deleted"))).toBe(false);
});

test("a base that is not the shape asked for starts over, and never stores its own keys as files", async () => {
  Sync.forget();
  const r = rig({ [`${T}worker.md`]: "W" });
  const spec = r.sync.folders().find((x: any) => x.key === "templates");
  const stale = { host: "n", files: { "worker.md": "W" }, made: { "worker.md": { done: "x" } } };   // a base 33f557c6 wrote
  for (const odd of [{ host: "n" }, { host: "n", files: "x" }, { files: "x" }, { host: "n", files: { "worker.md": 5 } }, stale, "str", ["a", "b"], 5]) {
    const base: any = { templates: odd };
    expect(await r.sync.folder("mini", base, spec)).toBe(null);
    expect(Object.keys(base.templates.files)).toEqual(["worker.md"]);
    expect(typeof base.templates.files["worker.md"]).toBe("string");
    expect(Object.keys(base.templates).sort()).toEqual(["files", "host"]);
  }
});

test("role templates: one listing a round, a failing file skips only itself, other .md files are left alone", async () => {
  Sync.forget();
  const r = rig({ [`${T}assistant.md`]: "A", [`${T}worker.md`]: "W", [`${T}notes.md`]: "N" });
  await r.sync.round();
  expect(existsSync(join(r.dirs.templates, "notes.md"))).toBe(false);
  r.reads.length = 0;
  await r.sync.round();
  expect(r.reads.filter((x) => x.startsWith(T))).toEqual([]);
  r.host[`${T}assistant.md`] = "A2";
  r.host[`${T}worker.md`] = "W2";
  const real = r.sync.read;
  r.sync.read = async (on: string, rel: string, sh?: string) => { if (rel === `${T}assistant.md`) throw new Error("boom"); return real(on, rel, sh); };
  await r.sync.round();
  expect(readFileSync(join(r.dirs.templates, "worker.md"), "utf8")).toBe("W2");
  expect(readFileSync(join(r.dirs.templates, "assistant.md"), "utf8")).toBe("A");
  expect(r.sync.last.error).toContain("assistant.md");
});

test("a host that lists none of its role templates is refused, not obeyed", async () => {
  Sync.forget();
  const r = rig({ [`${T}assistant.md`]: "A", [`${T}worker.md`]: "W" });
  await r.sync.round();
  for (const k of Object.keys(r.host)) delete r.host[k];
  await r.sync.round();
  expect(readFileSync(join(r.dirs.templates, "worker.md"), "utf8")).toBe("W");
  expect(r.sync.last.error).toContain("role instructions");
});

test("folder() takes a spec of any file kind, and its sh-less paths really read, write, list and set aside there", async () => {
  Sync.forget();
  const tmp = mkdtempSync(join(tmpdir(), "shep-sync-side-"));
  const dir = join(tmp, "mine"), hostHome = join(tmp, "host");
  mkdirSync(dir);
  mkdirSync(join(hostHome, ".config/side"), { recursive: true });
  writeFileSync(join(hostHome, ".config/side/a.json"), "H");
  writeFileSync(join(dir, "b.json"), "M");
  writeFileSync(join(dir, "c.txt"), "not ours");
  // a hub whose machine.exec runs the script in the host's home, as the real one does there
  const hub: any = { sandboxed: true, call: async (_m: string, p: any) => {
    const x = Bun.spawnSync(p.argv, { cwd: tmp, env: { HOME: hostHome, PATH: "/usr/bin:/bin" },
      stdin: p.input ? Buffer.from(p.input, "base64") : undefined });
    return { code: x.exitCode, stdout: x.stdout.toString("base64") };
  } };
  const fakeHost: any = { serving: () => false, reachable: () => true, hubName: () => "mini", hostNode: { id: "n" } };
  const sync: any = new Sync(hub, fakeHost, { templates: join(tmp, "tpl"), archetypes: join(tmp, "arch") });
  const spec = { key: "side", dir, rel: ".config/side", sh: "", pattern: /^[a-z]+\.json$/, noun: "sidecars",
    list: listingOf('d="$HOME/.config/side"; ', "d", "*.json") };
  const base: any = {};
  expect(await sync.folder("mini", base, spec)).toBe(null);
  expect(readFileSync(join(dir, "a.json"), "utf8")).toBe("H");
  expect(readFileSync(join(hostHome, ".config/side/b.json"), "utf8")).toBe("M");
  expect(existsSync(join(hostHome, ".config/side/c.txt"))).toBe(false);
  expect(Object.keys(base.side.files).sort()).toEqual(["a.json", "b.json"]);
  // a delete here is set aside there, not lost, and the next round leaves it gone
  unlinkSync(join(dir, "b.json"));
  expect(await sync.folder("mini", base, spec)).toBe(null);
  expect(existsSync(join(hostHome, ".config/side/b.json"))).toBe(false);
  expect(readdirSync(join(hostHome, ".config/side/.deleted")).length).toBe(1);
  expect(Object.keys(base.side.files)).toEqual(["a.json"]);
});

const tplKey = (f: string) => `${T}${f}`;
const hold = (r: any, stamp: string) => writeFileSync(r.dirs.holds[0], `held by ouroboros 1 install at ${stamp}: run \`ouroboros doctor\`\n`);
const record = (r: any, rec: any) => writeFileSync(r.dirs.record, JSON.stringify(rec));

test("while the installer's hold is on, the role files wait and the archetypes go on; a hold of a whole install is no hold", async () => {
  Sync.forget();
  const r = rig({ [tplKey("worker.md")]: "H" });
  writeFileSync(join(r.dirs.templates, "worker.md"), "L");
  r.put("a.md", "A");
  hold(r, "S1");
  await r.sync.round();
  expect(readFileSync(join(r.dirs.templates, "worker.md"), "utf8")).toBe("L");
  expect(r.host[tplKey("worker.md")]).toBe("H");
  expect(r.host[`${A}a.md`]).toBe("A");
  expect(r.sync.last.error).toContain("ouroboros doctor");   // and it says so
  record(r, { at: "S1", whole: false });       // not whole yet: still held
  await r.sync.round();
  expect(r.host[tplKey("worker.md")]).toBe("H");
  expect(readFileSync(join(r.dirs.templates, "worker.md"), "utf8")).toBe("L");
  record(r, { at: "S0", whole: true });        // a whole install, but not the one that holds: still held
  await r.sync.round();
  expect(readFileSync(join(r.dirs.templates, "worker.md"), "utf8")).toBe("L");
  expect(r.host[tplKey("worker.md")]).toBe("H");
  record(r, { at: "S1", whole: true });        // whole: the sync goes again
  await r.sync.round();
  expect(readFileSync(join(r.dirs.templates, "worker.md"), "utf8")).toBe("H");   // the serving machine's, first contact
});

test("the installer's record is read from beside the service, wherever the data folders are said to be", () => {
  const saved = { ...process.env };
  try {
    for (const k of ["XDG_DATA_HOME", "OUROBOROS_HOME"]) {
      process.env[k] = "/somewhere/else";
      const sync: any = new Sync({} as any, {} as any);
      expect(sync.recordFile()).toBe(join(import.meta.dir, "..", "installed.json"));   // the installer's RECORD, in SHARE
      delete process.env[k];
    }
  } finally { Object.assign(process.env, saved); }
});

test("the hold is read after the settings step: one that began during it holds the role files back", async () => {
  Sync.forget();
  const r = rig({ [tplKey("worker.md")]: "H" });
  writeFileSync(join(r.dirs.templates, "worker.md"), "L");
  const real = r.sync.read;
  r.sync.read = async (on: string, rel: string, sh?: string) => { if (rel === ".ouroboros/ouroboros.json") hold(r, "S9"); return real(on, rel, sh); };
  await r.sync.round();
  expect(readFileSync(join(r.dirs.templates, "worker.md"), "utf8")).toBe("L");
  expect(r.host[tplKey("worker.md")]).toBe("H");
});

test("a change in what a round did is logged once, and the way back too", async () => {
  Sync.forget();
  const r = rig({ [tplKey("worker.md")]: "H" });
  const saved = console.error, lines: string[] = [];
  console.error = (m: string) => { lines.push(m); };
  try {
    hold(r, "S1");
    await r.sync.round();
    await r.sync.round();
    expect(lines.length).toBe(1);
    expect(lines[0]).toContain("ouroboros doctor");
    unlinkSync(r.dirs.holds[0]);
    await r.sync.round();
    expect(lines.length).toBe(2);
    expect(lines[1]).toBe("sync: in step again");
  } finally { console.error = saved; }
});

test("a round that throws is logged once as a sync line, and sets last.error", async () => {
  Sync.forget();
  const r = rig({ [tplKey("worker.md")]: "H" });
  r.sync.read = async () => { throw new Error("the host went away"); };
  const saved = console.error, lines: string[] = [];
  console.error = (m: string) => { lines.push(m); };
  try {
    await r.sync.round();
    await r.sync.round();
  } finally { console.error = saved; }
  expect(lines).toEqual(["sync: the host went away"]);
  expect(r.sync.last.error).toBe("the host went away");
});

test("the hold is looked for where ouroboros-task looks, in the same order", () => {
  const sync: any = new Sync({} as any, {} as any);
  expect(sync.holdPaths()).toEqual([join(where().roots.state, "sync-hold"), join(HOME, ".ouroboros", "sync-hold")]);
});

// test/fixtures/sync-hold.json is also run against ouroboros-task's sync_held (test_sync_hold.py): one rule, two copies
test("the installer's hold is read as ouroboros-task reads it", () => {
  const cases = JSON.parse(readFileSync(join(import.meta.dir, "..", "test", "fixtures", "sync-hold.json"), "utf8"));
  expect(cases.length).toBeGreaterThan(5);
  for (const c of cases) {
    const dir = mkdtempSync(join(tmpdir(), "shep-hold-"));
    const holds = [join(dir, "state-hold"), join(dir, "old-place-hold")];
    c.holds.forEach((line: string | null, i: number) => { if (line !== null) writeFileSync(holds[i], `${line}\n`); });
    if (c.record) writeFileSync(join(dir, "installed.json"), JSON.stringify(c.record));
    const sync: any = new Sync({} as any, {} as any, { record: join(dir, "installed.json"), holds });
    expect([c.name, sync.held()]).toEqual([c.name, c.held]);
  }
});

test("the settings' mcp section reaches another machine, and comes from it", async () => {
  Sync.forget();
  const settings = join(mkdtempSync(join(tmpdir(), "shep-mcp-")), "settings.json");
  const saved = process.env.OUROBOROS_TASK_SETTINGS;
  process.env.OUROBOROS_TASK_SETTINGS = settings;
  try {
    const SET = { servers: { notes: { command: "npx", args: ["-y", "notes-mcp"], env: { K: "v" } }, docs: { url: "https://d.example/mcp" } }, scope: "guides" };
    const r = rig({});
    const REL = ".ouroboros/ouroboros.json";
    writeFileSync(settings, JSON.stringify({ version: 1, mcp: SET }));
    await r.sync.round();
    expect(JSON.parse(r.host[REL]).mcp).toEqual(SET);                  // here -> the other machine
    const other = { ...JSON.parse(r.host[REL]), mcp: { ...SET, servers: { ...SET.servers, more: { command: "m" } } } };
    r.host[REL] = JSON.stringify(other);
    await r.sync.round();
    expect(JSON.parse(readFileSync(settings, "utf8")).mcp.servers.more).toEqual({ command: "m" });   // the other machine -> here
  } finally { if (saved === undefined) delete process.env.OUROBOROS_TASK_SETTINGS; else process.env.OUROBOROS_TASK_SETTINGS = saved; }
});
