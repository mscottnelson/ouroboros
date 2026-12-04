import { afterAll, expect, test } from "bun:test";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

// a throwaway settings file, and no archetypes of the person's own
const dir = mkdtempSync(join(tmpdir(), "guide-archetype-"));
const file = join(dir, "settings.json");
process.env.OUROBOROS_TASK_SETTINGS = file;
process.env.OUROBOROS_TASK_ARCHETYPES = join(dir, "own");
process.env.OUROBOROS_NO_MIGRATE = "1";
const BIN = join(import.meta.dir, "..", "mods", "tasks", "bin", "ouroboros-task");
const { readGuideArchetypes } = await import("./guide-archetype.ts");
const { setConfig, configOf } = await import("./next.ts");
const { Settings } = await import("./settings.ts");
const read = () => JSON.parse(readFileSync(file, "utf8"));
const shop = { id: "sp1", name: "shop", machine: null, folder: "/x" };
const ygg = { id: "home", name: "Yggdrasil", machine: null, folder: "/h", root: true };

test("the picker offers only the guide-kind archetypes ouroboros-task lists", async () => {
  const names = (await readGuideArchetypes(BIN))!.map((a) => a.name);
  expect(names).toEqual(expect.arrayContaining(["guide", "lead", "yggdrasil", "dreamer"]));
  expect(names).not.toContain("worker");
  expect(names).not.toContain("helper");
  expect(names).not.toContain("reviewer");
});

test("the settings window's pick keeps spaces.<id>.guide.archetype; the default unsets it", async () => {
  await readGuideArchetypes(BIN);
  writeFileSync(file, JSON.stringify({ spaces: { sp1: { folder: "/x", agents: { reactions: false } } } }));
  setConfig("sp1", "guide.archetype", "lead", shop);
  expect(read().spaces.sp1).toMatchObject({ guide: { archetype: "lead" }, agents: { reactions: false } });
  setConfig("sp1", "guide.archetype", "guide", shop);
  expect(read().spaces.sp1.guide).toBeUndefined();
  setConfig("sp1", "guide.archetype", "dreamer", shop);
  setConfig("sp1", "guide.archetype", null, shop);
  expect(read().spaces.sp1.guide).toBeUndefined();
  // Yggdrasil's default is yggdrasil: plain guide is its own pick there
  setConfig("home", "guide.archetype", "guide", ygg);
  expect(read().spaces.home.guide).toEqual({ archetype: "guide" });
  setConfig("home", "guide.archetype", "yggdrasil", ygg);
  expect(read().spaces.home.guide).toBeUndefined();
  expect(() => setConfig("sp1", "guide.archetype", "worker", shop)).toThrow("Not one of the Guide archetypes.");
  expect(() => setConfig("all", "guide.archetype", "lead")).toThrow();
});

test("the window is told each space's Guide archetype and the choices", async () => {
  await readGuideArchetypes(BIN);
  writeFileSync(file, JSON.stringify({ spaces: { sp1: { folder: "/x", guide: { archetype: "lead" } } } }));
  const d = { agent: "claude" } as any;
  const c = configOf({ defaults: { Chats: d, Tasks: d, Reviews: d }, spaces: ["sp1", "sp2", "home"], root: "home", secrets: [], plans: [] });
  expect(c.guides).toEqual({ sp1: { name: "lead", own: true }, sp2: { name: "guide", own: false }, home: { name: "yggdrasil", own: false } });
  expect(c.guideArchetypes!.map((a) => a.name)).toContain("lead");
});

test("the service's setting action takes guide.archetype for a space too", async () => {
  await readGuideArchetypes(BIN);
  writeFileSync(file, JSON.stringify({ spaces: { sp1: { folder: "/x" } } }));
  const s = new Settings();
  s.start();
  s.set("guide.archetype", "lead", "sp1", shop);
  expect(read().spaces.sp1.guide).toEqual({ archetype: "lead" });
  const agents = s.sections(null, [shop]).find((x) => x.name === "Agents" && x.level === "sp1")!;
  const row = agents.rows.find((r) => r.key === "guide.archetype")!;
  expect(row.value).toBe("lead");
  expect(row.options).toEqual(expect.arrayContaining(["guide", "lead", "yggdrasil"]));
  expect(row.hint).toContain("next start");
  expect(() => s.set("guide.archetype", "lead")).toThrow();
  s.set("guide.archetype", null, "sp1", shop);
  expect(read().spaces.sp1.guide).toBeUndefined();
});

afterAll(() => rmSync(dir, { recursive: true, force: true }));

test("a space that kept yggdrasil (Okeanos's old name) reads as okeanos; nothing stored is rewritten", async () => {
  await readGuideArchetypes(BIN);
  const kept = JSON.stringify({ spaces: { sp1: { folder: "/x", guide: { archetype: "yggdrasil" } } } });
  writeFileSync(file, kept);
  const d = { agent: "claude" } as any;
  const c = configOf({ defaults: { Chats: d, Tasks: d, Reviews: d }, spaces: ["sp1", "home"], root: "home", secrets: [], plans: [] });
  expect(c.guides).toEqual({ sp1: { name: "okeanos", own: true }, home: { name: "okeanos", own: false } });
  expect(c.guideArchetypes!.map((a) => a.name)).not.toContain("yggdrasil");
  expect(readFileSync(file, "utf8")).toBe(kept);
});
