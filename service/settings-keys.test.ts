// Settings and the settings file, one to one (core/settings.js FILE_KEYS): every key a reader takes from the file has a
// row, every row has a key, and a change on either side is seen by the other.
import { expect, test } from "bun:test";
import { mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const ROOT = join(import.meta.dir, "..");
const tmp = mkdtempSync(join(tmpdir(), "ouro-keys-"));
const file = join(tmp, "settings.json");
process.env.OUROBOROS_TASK_SETTINGS = file;
const { Settings } = await import("./settings.ts");
const { FILE_KEYS, FILE_STATE, LEGACY_KEYS, DEFAULTS, choicesFrom } = (await import("../core/settings.js")) as any;

const keys = Object.keys(FILE_KEYS);
// a path a reader takes: a setting or a part of one, a section holding settings, state, or a key that is ignored now
const known = (p: string) => keys.some((k) => k === p || k.startsWith(`${p}.`) || p.startsWith(`${k}.`)) || FILE_STATE.includes(p) || LEGACY_KEYS.includes(p);
// rows that show or do something without a key in the file: what runs, Stop, Make home space, Serve from, the link
const ACTION = /^(machine\.(memtasks|stopkept\..*|stopped|makehome|old)|web\.(link|serve))$/;
const scope = { id: "sp1", name: "shop", machine: null, folder: "/shop", repo: "/shop" };
const START = { everywhere: { tasks: { review_rounds: 1 } }, machines: { local: { machine: { start_load: 2 } } } };
const fresh = () => writeFileSync(file, JSON.stringify(START));
const bare = (k: string) => k.replace(/@[\w.-]+$/, "");

const settings = () => {
  const s = new Settings();
  s.choices = choicesFrom({ claude: {}, codex: {} });
  return s;
};
function rows(s: InstanceType<typeof Settings>) {
  const all = s.sections({ on: true, link: null, why: null }, [scope], [], "local").flatMap((x) => x.rows.map((r) => ({ ...r, level: x.level ?? "all" })));
  return all.filter((r) => r.key && !ACTION.test(bare(r.key)) && !r.fixed || ["web.ignore_accounts", "web.links"].includes(bare(r.key)));
}

test("every key a reader takes from the file is in FILE_KEYS", () => {
  const py = Bun.spawnSync(["python3", "-c", "import json; from ouroboros_task.settings import DEFAULTS; print(json.dumps(DEFAULTS))"],
    { cwd: join(ROOT, "mods/tasks/bin"), env: { ...process.env, HOME: tmp } });
  const pyDefaults = JSON.parse(py.stdout.toString());
  const flat = (d: any) => Object.entries(d).flatMap(([s, v]: [string, any]) => (["worker", "reviewer", "coordinator"].includes(s) ? [s] : Object.keys(v).map((f) => `${s}.${f}`)));
  const read = new Set([...flat(pyDefaults), ...flat(DEFAULTS)]);
  // ouroboros-task: settings_for(...)["tasks"].get("x") and (layer.get("agents") or {}).get("x")
  const pyDir = join(ROOT, "mods/tasks/bin/ouroboros_task");
  for (const f of readdirSync(pyDir).filter((n) => n.endsWith(".py"))) {
    const src = readFileSync(join(pyDir, f), "utf8");
    const SEC = "(tasks|agents|automations|machine|backup|web|dreamers)";
    for (const m of src.matchAll(new RegExp(`\\["${SEC}"\\]\\)?(?:\\.get\\("|\\[")([a-z0-9_]+)"`, "g"))) read.add(`${m[1]}.${m[2]}`);
    for (const m of src.matchAll(new RegExp(`get\\("${SEC}"\\)(?: or \\{\\}\\))?\\)?\\.get\\("([a-z0-9_]+)"`, "g"))) read.add(`${m[1]}.${m[2]}`);
  }
  // the service and the shared core: file.everywhere?.a?.b
  for (const dir of ["service", "core"]) for (const f of readdirSync(join(ROOT, dir)).filter((n) => /\.(ts|js)$/.test(n) && !n.includes(".test."))) {
    for (const m of readFileSync(join(ROOT, dir, f), "utf8").matchAll(/everywhere\??\.([a-z_]+)(?:\??\.([a-z_]+))?/g)) read.add(m[2] ? `${m[1]}.${m[2]}` : m[1]);
  }
  expect([...read].filter((p) => !known(p))).toEqual([]);
});

test("every key in FILE_KEYS has its row in Settings, and every row its key", () => {
  fresh();
  const shown = new Set(rows(settings()).map((r) => bare(r.key)));
  const wanted = Object.values(FILE_KEYS) as string[];
  expect(wanted.filter((k) => !k.startsWith("web:") && !shown.has(k))).toEqual([]);
  expect([...shown].filter((k) => !wanted.includes(k))).toEqual([]);
});

// one other value for each kind of row
const SAMPLE: Record<string, string> = {
  "agents.feedback_repo": "owner/name", "agents.weights": '{"opus":0.5}', "tasks.branch": "t/{slug}", "tasks.base": "dev",
  "tasks.claude_flags": '["--x"]', "tasks.codex_flags": '["--y"]', "machine.start_folder": "~/w", "tasks.worktree_root": "~/wt", "dreamers.on": "Gardener, Router",
};
const PICK = JSON.stringify({ agent: "codex", model: "gpt-x", effort: "high" });

test("a change in Settings is written to the file, and a change in the file shows in Settings", () => {
  fresh();
  const s = settings();
  // a pick list with nothing else to pick (the Guide archetypes, read from ouroboros-task) has its own tests
  const todo = rows(s).filter((r) => !r.fixed && !r.disabled && !(r.options && r.options.length < 2));
  expect(todo.length).toBeGreaterThan(30);
  for (const r of todo) {
    fresh();
    const level = r.key.includes("@") ? "all" : r.level === "all" ? "all" : r.level;
    const now = () => rows(s).find((x) => x.key === r.key && x.level === r.level)!;
    const before = now().value;
    const other = r.agent ? PICK : r.options?.find((o) => o !== before) ?? r.steps?.find((o) => o !== before) ?? SAMPLE[bare(r.key)] ?? "words";
    s.set(r.key, other, level, level === "all" ? null : scope);
    const written = readFileSync(file, "utf8");
    expect([r.key, written]).not.toEqual([r.key, JSON.stringify(START)]);
    expect([r.key, now().value]).not.toEqual([r.key, before]);
    // the file put back by hand: Settings shows what it says
    fresh();
    expect([r.key, now().value]).toEqual([r.key, before]);
    // and the file's words shown again
    writeFileSync(file, written);
    expect([r.key, now().value]).not.toEqual([r.key, before]);
  }
});

test("what the web app draws itself is a real row, and each of its own controls is there", () => {
  fresh();
  const { WEB_OWN } = require("../core/settings.js");
  const shown = rows(settings()).map((r) => r.key);
  expect(WEB_OWN.filter((k: string) => !shown.some((x) => (k.endsWith("@") ? x.startsWith(k) : x === k)))).toEqual([]);
  const web = ["web/src/settings.tsx", "web/plugins/shortcuts/client.tsx", "web/plugins/analytics/client.tsx"].map((f) => readFileSync(join(ROOT, f), "utf8")).join("\n");
  // the repo page draws the repo's own rows (through a space on it), Everywhere's page Everywhere's
  expect(web).toContain('page="Tasks" place={repo.spaces[0]}');
  const CONTROL: Record<string, string> = { reviewBoth: "'reviewBoth'", plugins: "`plugin.${", shortcuts: "'shortcuts.letters'", analytics: "do: 'set'" };
  const used = [...new Set((Object.values(FILE_KEYS) as string[]).filter((k) => k.startsWith("web:")).map((k) => k.slice(4)))];
  expect(used.filter((c) => !CONTROL[c] || !web.includes(CONTROL[c]))).toEqual([]);
});

// Each row's tooltip (core/settings.js HELP): one place, read by the web app and written into docs/settings.md.
test("every key in FILE_KEYS has its tooltip, and docs/settings.md says the same words", () => {
  const { HELP, helpTable } = require("../core/settings.js");
  const wanted = [...new Set(Object.values(FILE_KEYS) as string[])];
  expect(wanted.filter((k) => !(typeof HELP[k] === "string" && HELP[k].trim()))).toEqual([]);
  const doc = readFileSync(join(ROOT, "docs/settings.md"), "utf8");
  const block = doc.match(/<!-- settings-help -->\n([\s\S]*?)<!-- end settings-help -->/)?.[1];
  expect(block, "docs/settings.md's tooltip table is stale: run bun bin/settings-help").toBe(helpTable());
});

test("each row the web app draws itself shows its tooltip", () => {
  const { WEB_OWN } = require("../core/settings.js");
  const web = ["web/src/settings.tsx", "web/plugins/shortcuts/client.tsx", "web/plugins/analytics/client.tsx"].map((f) => readFileSync(join(ROOT, f), "utf8")).join("\n");
  const own = [...WEB_OWN.filter((k: string) => !k.endsWith("@")), ...new Set((Object.values(FILE_KEYS) as string[]).filter((k) => k.startsWith("web:")))];
  expect(own.filter((k: string) => !web.includes(`"${k}"`) && !web.includes(`HELP['${k}']`))).toEqual([]);
  // (help="key", or the key as a row's help); the service's rows (ServiceRow), and every machine's own limits (limitsDialog), by their key
  expect([web.includes("help: row.key"), web.includes("help={row.key}")]).toEqual([true, true]);
  // every key the web names is one HELP has (a typo would draw no ⓘ), and every device row's text is used
  const { HELP } = require("../core/settings.js");
  const named = [...web.matchAll(/help="([^"]+)"|"(role\.\w+)"/g)].map((m) => m[1] ?? m[2]);
  expect(named.filter((k) => !HELP[k])).toEqual([]);
  expect(Object.keys(HELP).filter((k) => k.startsWith("device.") && !named.includes(k))).toEqual([]);
});
