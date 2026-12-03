// A fleet of machines, each its own Sync with its own base and installer record, one serving at a time: the role files
// the installers write and the person edits end the same on every machine, and no edit of the person's is lost.
import { expect, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { tmpdir } from "node:os";
import { basename, join } from "node:path";
import { Sync } from "./sync.ts";
import { DATA } from "./paths.ts";

const BASE = join(DATA, "host-base.json");
const TPL = ".config/herdr-core/templates";
const KEY = `${TPL}/worker.md`;
const sha = (t: string) => createHash("sha256").update(t).digest("hex");
const RE = /^(assistant|worker|reviewer)\.md$/;

type M = { name: string; dir: string; record: string; hold: string; held?: boolean; base: any; sync: any };
let hostM: M;
let stamp = 0;

function machine(name: string): M {
  const root = mkdtempSync(join(tmpdir(), `shep-fleet-${name}-`));
  const dirs = { templates: join(root, "templates"), archetypes: join(root, "archetypes"), record: join(root, "installed.json"), holds: [join(root, "sync-hold")] };
  mkdirSync(dirs.templates);
  mkdirSync(dirs.archetypes);
  const m: any = { name, dir: dirs.templates, record: dirs.record, hold: dirs.holds[0], base: {} };
  const fakeHost: any = { serving: () => hostM === m, reachable: () => true, hubName: () => hostM.name,
    get hostNode() { return { id: hostM.name }; }, fromHost: () => () => null, toHost: () => () => null };
  const sync: any = new Sync({} as any, fakeHost, dirs);
  sync.read = async (_on: string, rel: string) => {
    if (!rel.startsWith(`${TPL}/`)) return null;
    const p = join(hostM.dir, basename(rel));
    return existsSync(p) ? readFileSync(p, "utf8") : null;
  };
  sync.write = async (_on: string, rel: string, text: string) => { if (rel.startsWith(`${TPL}/`)) writeFileSync(join(hostM.dir, basename(rel)), text); };
  sync.remove = async (_on: string, rel: string) => { throw new Error(`remove ${rel} on ${hostM.name}`); };
  sync.list = async (_on: string, spec: { rel: string }) => spec.rel !== TPL ? new Map() :
    new Map(readdirSync(hostM.dir).filter((f) => RE.test(f)).map((f) => [f, sha(readFileSync(join(hostM.dir, f), "utf8"))]));
  m.sync = sync;
  return m;
}

async function round(...ms: M[]) {
  for (const m of ms) {
    writeFileSync(BASE, JSON.stringify(m.base));
    await m.sync.round();
    m.base = JSON.parse(readFileSync(BASE, "utf8"));
    if (!m.held) expect([m.name, m.sync.last.error]).toEqual([m.name, null]);
  }
}
const file = (m: M, f = "worker.md") => (existsSync(join(m.dir, f)) ? readFileSync(join(m.dir, f), "utf8") : null);
const put = (m: M, text: string, f = "worker.md") => writeFileSync(join(m.dir, f), text);
const extras = (m: M) => readdirSync(m.dir).filter((f) => !RE.test(f));
function install(m: M, data: string, released: string[] = []) {
  let rec: any = {};
  try { rec = JSON.parse(readFileSync(m.record, "utf8")); } catch {}
  const files = rec.files ?? {};
  const cur = file(m);
  let how: string;
  if (cur === null) how = "new";
  else if (sha(cur) === sha(data)) how = "same";
  else if (files[KEY] === sha(cur)) how = "update";
  else if (released.map(sha).includes(sha(cur))) how = "update";
  else how = "keep";
  if (how === "keep") writeFileSync(join(m.dir, "worker.md.new"), data);
  else { if (how !== "same") put(m, data); files[KEY] = sha(data); }
  writeFileSync(m.record, JSON.stringify({ ...rec, files, at: `S${++stamp}`, whole: true }));
  return how;
}

const same = (ms: M[], want?: string) => { for (const m of ms) expect([m.name, file(m)]).toEqual([m.name, want ?? file(ms[0])]); };
const settle = async (ms: M[]) => { for (let i = 0; i < 3; i++) await round(...ms); };
function fleet() {
  Sync.forget();
  const L = machine("L"), S = machine("S"), T = machine("T");
  hostM = S;
  return { L, S, T };
}

test("A: installs on different machines and an edit between them end the same everywhere, the edit kept", async () => {
  const { L, S, T } = fleet();
  for (const m of [L, S, T]) install(m, "V2");
  await round(L, T);
  install(L, "V3", ["V2"]);
  await settle([L, T]);
  put(L, "E");
  await settle([L, T]);
  install(S, "V3", ["V2"]);
  await settle([L, T]);
  install(L, "V4", ["V1", "V2", "V3"]);
  await settle([L, T]);
  same([L, S, T], "E");   // each install kept the person's edit and left its own beside it (.new)
  hostM = T;
  await settle([L, S]);
  same([L, S, T], "E");
});

test("A': without the edit, the last install is every machine's", async () => {
  const { L, S, T } = fleet();
  for (const m of [L, S, T]) install(m, "V2");
  await round(L, T);
  install(L, "V3", ["V2"]);
  await settle([L, T]);
  same([L, S, T], "V3");
  install(S, "V4", ["V1", "V2", "V3"]);
  await settle([L, T]);
  same([L, S, T], "V4");
  hostM = T;
  await settle([L, S]);
  same([L, S, T], "V4");
});

test("B: after an edit on the laptop, copying the installer's V3 back goes over as the edit it is", async () => {
  const { L, S, T } = fleet();
  for (const m of [L, S, T]) install(m, "V2");
  await round(L, T);
  install(L, "V3", ["V2"]);
  await settle([L, T]);
  put(L, "E");
  await settle([L, T]);
  same([L, S, T], "E");
  put(L, "V3");
  await settle([L, T]);
  same([L, S, T], "V3");
});

test("C: the same after a Serve from to another machine", async () => {
  const { L, S, T } = fleet();
  for (const m of [L, S, T]) install(m, "V2");
  await round(L, T);
  install(L, "V3", ["V2"]);
  await settle([L, T]);
  put(L, "E");
  await settle([L, T]);
  hostM = T;
  await settle([L, S]);
  same([L, S, T], "E");
  put(L, "V3");
  await settle([L, S]);
  same([L, S, T], "V3");
});

test("D: a new machine joins a fleet whose role file the person edited: it gets the person's, keeps its own beside it", async () => {
  const { L, S } = fleet();
  install(S, "V3");
  put(S, "PERSON");
  install(L, "V3");
  await settle([L]);
  same([L, S], "PERSON");
  expect(extras(L).some((f) => f.startsWith(".worker.md.conflict-"))).toBe(true);
});

test("E: Serve from to a machine whose own install is newer: every machine ends on it", async () => {
  const { L, S, T } = fleet();
  for (const m of [L, S, T]) install(m, "V2");
  await round(L, T);
  install(T, "V3", ["V2"]);
  await settle([L, T]);
  hostM = T;
  await settle([L, S]);
  same([L, S, T], "V3");
});

/** An install here that did not get to its end: the hold is on and the record says it is not whole. */
function held(m: M) {
  m.held = true;
  writeFileSync(m.hold, "held by ouroboros 1 install at SH: run `ouroboros doctor`\n");
  writeFileSync(m.record, JSON.stringify({ at: "SH", whole: false }));
}
function whole(m: M) {
  m.held = false;
  writeFileSync(m.record, JSON.stringify({ at: "SH", whole: true }));
}

test("F: a machine whose install is not whole waits, keeps its role files, and joins in once it is whole", async () => {
  const { L, S, T } = fleet();
  for (const m of [L, S, T]) install(m, "V2");
  await round(L, T);
  held(L);
  put(S, "E");                  // the person's edit on the serving machine
  await settle([T]);
  await round(L);
  expect(file(L)).toBe("V2");   // untouched while held, and it says why
  expect(L.sync.last.error).toContain("ouroboros doctor");
  whole(L);
  await settle([L, T]);
  same([L, S, T], "E");
});

// Serve from copies the old host's three role files over the new host's (service/serve-from.ts), not through the sync
function serveFrom(to: M) {
  for (const f of readdirSync(hostM.dir).filter((x) => RE.test(x))) writeFileSync(join(to.dir, f), readFileSync(join(hostM.dir, f), "utf8"));
  hostM = to;
}

test("G: Serve from to a machine overwrites its role files with the old host's; no .conflict- copy of what it had", async () => {
  const { L, S, T } = fleet();
  for (const m of [L, S, T]) install(m, "V2");
  await round(L, T);
  put(T, "T-EDIT");             // T's person's edit, not synced yet
  serveFrom(T);
  await settle([L, S]);
  same([L, S, T], "V2");
  // KNOWN GAP (not fixed here): T's edit went nowhere. serve-from.ts writes the three role files (:144-150) and every
  // archetype (:151-161) over it directly, with no .conflict- copy, so the loss is certain while the target is held
  // (the sync is waiting, and the write does not look at the hold) and likewise when it is not.
  expect(readdirSync(T.dir).concat(readdirSync(S.dir), readdirSync(L.dir)).filter((f) => f.includes("conflict"))).toEqual([]);
  expect([L, S, T].map((m) => file(m)).includes("T-EDIT")).toBe(false);
});
