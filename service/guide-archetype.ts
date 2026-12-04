// A space's Guide archetype (spaces.<id>.guide.archetype, read by ouroboros-task archetypes.py guide_name): the
// guide-kind archetypes `ouroboros-task archetypes --json` lists here, and the value a pick keeps. Unset means the
// default: `okeanos` for Okeanos's, plain assistant.md (the `guide` base) for any other, so picking the default
// unsets it. A Guide reads it when it starts: a change applies at its next start.
import { spawn } from "./spawn.ts";

export type GuideArchetype = { name: string; about: string | null; draft: boolean };

/** The last list read (readGuideArchetypes); null until one was. */
export let guideArchetypes: GuideArchetype[] | null = null;

/** Lists the guide-kind archetypes ouroboros-task composes here (broken ones left out), and keeps them; null when it can't. */
export async function readGuideArchetypes(bin = "ouroboros-task"): Promise<GuideArchetype[] | null> {
  try {
    const p = spawn([bin, "archetypes", "--json"], { stdout: "pipe", stderr: "ignore", stdin: "ignore" });
    const out = await new Response(p.stdout).text();
    if ((await p.exited) !== 0) return guideArchetypes;
    const rows = JSON.parse(out);
    if (!Array.isArray(rows)) return guideArchetypes;
    guideArchetypes = rows.filter((r) => r?.kind === "guide" && !r.error && typeof r.name === "string")
      .map((r) => ({ name: r.name, about: typeof r["pick-when"] === "string" ? r["pick-when"] : null, draft: r.status === "draft" }));
    return guideArchetypes;
  } catch { return guideArchetypes; }
}

/** Old names a space may have kept, read as the new one unless an archetype still has the old name (archetypes.py ALIASES). */
const ALIASES: Record<string, string> = { yggdrasil: "okeanos" };
const resolve = (name: string) => (ALIASES[name] && !(guideArchetypes ?? []).some((a) => a.name === name) ? ALIASES[name] : name);

/** The root's is okeanos, or a person's own yggdrasil kept from before the rename (archetypes.py guide_name). */
export const guideDefault = (root: boolean) => (root ? resolve("yggdrasil") : "guide");

/** What a space's Guide starts as now, and whether the space set it itself. */
export function guideOf(file: any, space: string, root: boolean): { name: string; own: boolean } {
  const v = file?.spaces?.[space]?.guide?.archetype;
  return typeof v === "string" && v ? { name: resolve(v), own: true } : { name: guideDefault(root), own: false };
}

/** Puts a pick into a space's layer of the settings file: null or the default unsets it; a name not listed is refused. */
export function putGuide(layer: any, pick: unknown, root: boolean) {
  const name = pick === null || pick === undefined || pick === "" ? null : String(pick);
  if (name !== null && !(guideArchetypes ?? []).some((a) => a.name === name)) throw new Error("Not one of the Guide archetypes.");
  const g = { ...(layer.guide ?? {}) };
  if (name === null || name === guideDefault(root)) delete g.archetype; else g.archetype = name;
  if (Object.keys(g).length) layer.guide = g; else delete layer.guide;
}

/** As Settings › Agents says it under the pick. */
export const GUIDE_ARCHETYPE = {
  title: "Guide archetype",
  about: "Who this space's Guide starts as. Applies at the Guide's next start.",
};
