// Fleet's agents: every live agent herdr-core holds now, from the hub's terminal list (read only), and
// where each belongs. A count here is measured, never inferred from task rows.
import type { CoreTerminal } from "./hc/protocol.ts";
import type { LiveAgent } from "../web/shared/types.ts";
import { inFront } from "../core/send.js";
import { HELPER_ROLES, parentAddr } from "../core/chat-view.js";

type Facts = {
  spaces: { id: string; assistant?: string | null }[];
  rows: { slug: string; id: unknown; ref: string; machine?: string | null }[];
  tasks: { id: string; place: string }[];
};

const stateOf = (s: string): LiveAgent["state"] => (s === "working" ? "working" : s === "blocked" ? "blocked" : s === "error" ? "stalled" : "idle");
const CLI = /^(claude|codex|gemini|cursor-agent|opencode|amp)/;

/** a live terminal with an agent in front (a plain shell is none, whatever status hc kept: model.ts agentsOf): what
 *  Fleet counts, and whose chat opens by t:<address> (compat.ts) */
export function isLiveAgent(k: CoreTerminal): boolean {
  const st = k.status && typeof k.status === "object" ? k.status.state : null;
  return !!st && k.state === "live" && ["agent", null].includes(inFront(k) as any);
}

export function liveAgents(terminals: CoreTerminal[], f: Facts): LiveAgent[] {
  const guideOf = new Map(f.spaces.filter((s) => s.assistant).map((s) => [s.assistant!, s.id]));
  const taskOf = new Map(f.rows.map((r) => [`${r.machine ?? ""}|${r.slug}#${r.id}`, r.machine ? `${r.machine}:${r.ref}` : r.ref]));
  const placeOf = new Map(f.tasks.map((t) => [t.id, t.place]));
  const out = new Map<string, LiveAgent>();
  for (const k of terminals) {
    if (!isLiveAgent(k)) continue;
    const st = k.status!.state;
    const machine = k.address.includes("/") ? k.address.split("/")[0] : null;
    const role = k.labels?.["ouroboros.role"];
    const task = taskOf.get(`${machine ?? ""}|${k.labels?.["ouroboros.task"]}`);
    const parent = parentAddr(k) ?? undefined;
    const place = guideOf.get(k.address) ?? (task ? placeOf.get(task) : undefined);
    const fg = String((k as any).foreground?.name ?? "").split("/").pop() ?? "";
    // a Claude Code's foreground is its version ("2.1.335"): its status's app names it ("claude-code")
    const cli = k.labels?.["ouroboros.agent"] ?? CLI.exec(fg)?.[1] ?? CLI.exec(String(k.status?.app ?? ""))?.[1] ?? CLI.exec(String((k as any).agent ?? ""))?.[1];
    const line = String(k.status?.msg || k.status?.title || "").trim().slice(0, 200);
    out.set(k.address, {
      address: k.address, machine, state: stateOf(st),
      ...(k.status_ms ? { since: Number(k.status_ms) } : {}), ...(cli ? { cli } : {}), ...(line ? { line } : {}),
      role: guideOf.has(k.address) || role === "coordinator" ? "guide" : HELPER_ROLES.includes(role) ? "helper" : task ? "worker" : "agent",
      ...(parent ? { parent } : {}), ...(task ? { task } : {}), ...(place ? { place } : {}),
      ...(!task && !place && k.name ? { name: String(k.name) } : {}),
    });
  }
  // a sub-agent with no labels of its own belongs where its parent does: a worker's child is a helper of its task
  for (let changed = true, rounds = 0; changed && rounds < 8; rounds++) {
    changed = false;
    for (const a of out.values()) {
      const p = a.parent ? out.get(a.parent) : undefined;
      if (!p || (a.task && a.place) || (!p.task && !p.place)) continue;
      if (!a.task && p.task) { a.task = p.task; if (a.role === "agent") a.role = "helper"; changed = true; }
      if (!a.place && p.place) { a.place = p.place; changed = true; }
      if (a.task || a.place) delete a.name;
    }
  }
  return [...out.values()].map((a) => Object.fromEntries(Object.entries(a).filter(([, v]) => v !== undefined)) as LiveAgent);
}
