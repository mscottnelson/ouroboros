// Main lands live (ouroboros_task/main_lands.py): how main's last landing on this machine went, from the runner's
// status.json, for every page (live.ts sends it as an "update"), read again only when the file changes.
import { readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { where } from "./paths.ts";
import type { UpdateStatus } from "../web/shared/types.ts";

export const statusFile = (env: Record<string, string | undefined> = process.env) =>
  join(env.OUROBOROS_TASK_STORE || where().tasks, ".main-lands", "status.json");

export function landStatus(file = statusFile()) {
  let seen = "";
  let now: UpdateStatus | null = null;
  return (): UpdateStatus | null => {
    let stamp = "";
    try { const s = statSync(file); stamp = `${s.mtimeMs}:${s.size}`; } catch { return (now = null); }
    if (stamp === seen) return now;
    seen = stamp;
    try {
      const v = JSON.parse(readFileSync(file, "utf8"));
      now = v && typeof v.to === "string" && typeof v.state === "string" ? { from: v.from ?? null, to: v.to, n: Number(v.n) || 0, subject: String(v.subject ?? ""), state: v.state, ...(v.error ? { error: String(v.error) } : {}), at: Number(v.at) || 0 } : null;
    } catch { now = null; }
    return now;
  };
}
