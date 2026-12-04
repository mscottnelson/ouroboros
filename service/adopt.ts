// Adopt sessions (web/plugins/adopt): the person's own Claude Code and Codex sessions on this machine become tasks
// that resume them. ouroboros-task finds them (`sessions`) and takes each (`adopt`); a session in a folder with no
// space gets a new space there first. Offered once on its own while there are no tasks (everywhere.adopt_offered).
import { readSettings, writeSettings } from "./settings.ts";

type Ran = { code: number; stdout: string; stderr: string };
export type Item = { agent: "claude" | "codex"; session: string; title: string; cwd: string; space: string | null };
export type Done = { session: string; ok: boolean; error?: string; space?: string };

const SID = /^[0-9A-Za-z][0-9A-Za-z-]{7,79}$/;

/** one row the page sent, checked, or null */
export function itemOf(v: any): Item | null {
  if (!v || typeof v !== "object" || (v.agent !== "claude" && v.agent !== "codex") || !SID.test(String(v.session))) return null;
  if (typeof v.cwd !== "string" || !v.cwd.startsWith("/") || v.cwd.includes("\0")) return null;
  const title = typeof v.title === "string" ? v.title.trim().slice(0, 80) : "";
  const space = typeof v.space === "string" && /^[\w.-]{1,80}$/.test(v.space) ? v.space : null;
  return { agent: v.agent, session: String(v.session), title, cwd: v.cwd, space };
}

const lastLine = (r: Ran, or: string) => {
  try { const o = JSON.parse(r.stdout); if (o?.error) return String(o.error); } catch {}
  return (r.stderr || r.stdout).trim().split("\n").pop() || or;
};

export async function sessions(run: (cmd: string[]) => Promise<Ran>): Promise<{ sessions: any[]; error?: string }> {
  const r = await run(["ouroboros-task", "sessions", "--json"]);
  try { if (r.code === 0) return { sessions: JSON.parse(r.stdout).sessions ?? [] }; } catch {}
  return { sessions: [], error: lastLine(r, "Couldn't list your sessions.") };
}

/** each one adopted in turn; a folder with no space gets one (newSpace), made once for all its sessions */
export async function adoptAll(items: Item[], run: (cmd: string[]) => Promise<Ran>, makeSpace: (cwd: string) => Promise<string>): Promise<Done[]> {
  const made = new Map<string, Promise<string>>();
  const out: Done[] = [];
  for (const it of items) {
    try {
      let space = it.space;
      if (!space) {
        if (!made.has(it.cwd)) made.set(it.cwd, makeSpace(it.cwd));
        space = await made.get(it.cwd)!;
      }
      const bare = space.slice(space.lastIndexOf("/") + 1);
      const r = await run(["ouroboros-task", "adopt", it.session, "--agent", it.agent, ...(it.title ? [`--title=${it.title}`] : []),
        "--space", bare, "--folder", it.cwd, "--json"]);
      out.push(r.code === 0 ? { session: it.session, ok: true, space } : { session: it.session, ok: false, error: lastLine(r, "It wasn't adopted.") });
    } catch (e) {
      out.push({ session: it.session, ok: false, error: (e as Error).message });
    }
  }
  return out;
}

export const offered = (f: any = readSettings()) => f?.everywhere?.adopt_offered === true;

/** the first-run offer was seen (adopted or dismissed): never again */
export function markOffered() {
  const f = readSettings();
  if (offered(f)) return;
  (f.everywhere ??= {}).adopt_offered = true;
  writeSettings(f);
}
