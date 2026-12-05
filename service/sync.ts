// Settings in step with the machine that serves the web app (Serve from, core/host.js). The host holds the truth:
// the settings file (~/.config/ouroboros/settings.json), the role instructions (~/.config/herdr-core/templates/*.md)
// and the person's archetypes (~/.config/ouroboros/archetypes/*.md, every one there). This machine's window and
// ouroboros-task go on reading and writing their own copies here, so every 5 s, while the host can be reached, this
// service merges the two: each side's own changes since they were last the same go to the other (the host's when both
// changed one; the settings' keys one by one, the role instructions and archetypes whole files, see folder()). The file is moved between the two machines' names (core/host.js relocateSettings); what they were
// last is kept in host-base.json in the service's folder. The host itself, or no host set: nothing to do.
import { existsSync, readFileSync, readdirSync, writeFileSync, renameSync, mkdirSync } from "node:fs";
import { createHash } from "node:crypto";
import { join, dirname, resolve } from "node:path";
import type { Hub } from "./hub.ts";
import type { Host } from "./host.ts";
import { DATA, HOME, settingsFile, underTest, where, writableSettings } from "./paths.ts";
import * as HC from "../core/host.js";
import { ARCHETYPE_FILE, ARCHETYPES_LIST, ARCHETYPES_SH, archetypesDir, listed, SH, TEMPLATES_LIST, TEMPLATES_SH } from "../core/paths.js";

const { relocateSettings, merge3, pickFile } = HC as any;
const REL = ".ouroboros/ouroboros.json";   // the settings file: its old place, as a name (read and written through SH)
const TEMPLATE_FILE = /^(assistant|worker|reviewer)\.md$/;
const TPL_REL = ".config/herdr-core/templates";   // a template's name here; on each machine it is where herdr-core reads it (#1182)
const TPL_SH = TEMPLATES_SH + 'f="$SHEP_TEMPLATES/$(basename "$1")"; ';
const ARCH_REL = ".config/ouroboros/archetypes";   // as TPL_REL: on each machine where its archetypes are
const ARCH_SH = ARCHETYPES_SH + 'f="$SHEP_ARCHETYPES/$(basename "$1")"; ';
const PLAIN_SH = 'f="$HOME/$1"; ';   // a home-relative name as it is, there
const sha = (t: string) => createHash("sha256").update(t).digest("hex");
const BASE = join(DATA, "host-base.json");
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

function readJson(path: string): any {
  try { return JSON.parse(readFileSync(path, "utf8")); } catch (e: any) { return e?.code === "ENOENT" ? null : undefined; }
}
function writeAtomic(path: string, text: string) {
  // a test writes only throwaway files, never the person's home (their templates, their settings)
  if (underTest() && resolve(path).startsWith(`${resolve(HOME)}/`)) throw new Error("A test may not write the real home folder.");
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(`${path}.host-tmp`, text, { mode: 0o600 });
  renameSync(`${path}.host-tmp`, path);
}
/** A folder of whole files kept in step with the host (Sync.folder): the same rules for every kind. */
export interface FolderSpec {
  key: string;        // where in host-base.json what they were last is kept
  dir: string;        // this machine's folder
  rel: string;        // the host's folder as a home-relative name (no trailing slash)
  sh: string;         // a shell prefix that sets $f from "$1" (a home-relative name) there; "" for $HOME/<name>
  list: string;       // a shell script printing "<sha256> <name>" a line for each file there (core/paths.js listingOf)
  required?: boolean; // files every install needs: a delete on one side is undone from the other, never synced
  legacyFlat?: boolean; // its base was once a flat name -> text map, to carry over (the role files)
  whileHeld?: "wait";   // the installer's sync hold keeps this folder out of the round (it writes these files itself)
  pattern: RegExp;    // the names that are theirs: nothing else in either folder is touched
  noun: string;       // for the messages: "archetypes", "role instructions"
}
// path stamped with the time, never one already there: two in one millisecond each keep their own
const fresh = (base: string) => { let p = `${base}${Date.now()}`; for (let n = 2; existsSync(p); n++) p = `${base}${Date.now()}-${n}`; return p; };
// a file going away here: into .deleted/ beside it (a name no archetype has), so it can be put back
function setAside(dir: string, f: string) {
  if (underTest() && resolve(dir).startsWith(`${resolve(HOME)}/`)) throw new Error("A test may not write the real home folder.");
  mkdirSync(join(dir, ".deleted"), { recursive: true });
  try { renameSync(join(dir, f), fresh(join(dir, ".deleted", `${f}.`))); } catch (e: any) { if (e?.code !== "ENOENT") throw e; }
}
// a settings file as it reads here, without what only a pushed copy has
const own = (f: any) => { const { pushed_from: _p, here: _h, ...rest } = f ?? {}; return rest; };

export class Sync {
  private busy = false;
  /** what the last round did (the log has each change of it) */
  last: { at: number; error: string | null } = { at: 0, error: null };

  /** Records what the round did, and says so in the service's log when it differs from the last. */
  private note(error: string | null) {
    if (error !== this.last.error) console.error(error ? `sync: ${error}` : "sync: in step again");
    this.last = { at: Date.now(), error };
  }

  /** dirs: this machine's folders (a test's own; else where herdr-core reads the templates, and the archetypes') */
  constructor(private hub: Hub, private host: Host, private dirs: { templates?: string; archetypes?: string; record?: string; holds?: string[] } = {}) {}

  /** A test may not write another machine's files, unless its hub is a sandbox that runs them in a throwaway home. */
  private guardRemote() {
    if (underTest() && (this.hub as any).sandboxed !== true) throw new Error("A test may not write another machine's files.");
  }

  /** The installer's record: SHARE/installed.json, SHARE being the folder this service runs from (the installer's
   *  RECORD; base.py _share() finds it the same way), whatever XDG_DATA_HOME or OUROBOROS_HOME say. */
  private recordFile() { return this.dirs.record ?? join(import.meta.dir, "..", "installed.json"); }

  /** What the installer last recorded, or null. */
  private installRecord(): any {
    try { return JSON.parse(readFileSync(this.recordFile(), "utf8")); } catch { return null; }
  }

  /** The installer's hold is on, by ouroboros-task's rule (base.py sync_held, test/fixtures/sync-hold.json): the first
   *  hold there is decides, and one whose install got to its end whole is none. */
  holdPaths() { return this.dirs.holds ?? [join(where().roots.state, "sync-hold"), join(HOME, ".ouroboros", "sync-hold")]; }

  private held(): boolean {
    for (const p of this.holdPaths()) {
      let line: string;
      try { line = readFileSync(p, "utf8").split("\n")[0].trim(); } catch { continue; }
      const at = / install at (\S+?):/.exec(line)?.[1], rec = this.installRecord();
      return !(at && rec?.at === at && rec.whole !== false);
    }
    return false;
  }

  private templatesHere() { return this.dirs.templates ?? where().templates; }
  private archetypesHere() { return this.dirs.archetypes ?? archetypesDir(HOME, process.env); }

  /** The files the host has in a folder: name -> sha256 (core/paths.js listingOf), in one call. */
  private async list(on: string, spec: FolderSpec): Promise<Map<string, string>> {
    const r = await this.hub.call<{ code: number; stdout: string }>("machine.exec", { on, argv: ["sh", "-c", spec.list], timeout: 20 }, 25_000);
    if (r.code !== 0) throw new Error(`couldn't list the ${spec.noun} there`);
    return listed(Buffer.from(r.stdout ?? "", "base64").toString("utf8"));
  }

  /** A file deleted here goes on the host too: into .deleted/ there, as here (setAside). */
  private async remove(on: string, rel: string, sh: string) {
    this.guardRemote();
    const argv = ["sh", "-c", sh + '[ -e "$f" ] || exit 0; d="$(dirname "$f")/.deleted"; mkdir -p "$d" && mv -f "$f" "$d/$(basename "$f").$2"', "sh", rel, String(Date.now())];
    const r = await this.hub.call<{ code: number }>("machine.exec", { on, argv, timeout: 20 }, 25_000);
    if (r.code !== 0) throw new Error(`couldn't delete ${rel} there`);
  }

  /** A folder's files, every one either side has, each file whole (core/host.js pickFile), against what they were
   *  last with this host (base[spec.key], kept per host: a new host is a first contact, so nothing is deleted for
   *  lacking there). The host wins; a copy here that loses is kept beside it (.<name>.conflict-<ms>[-<n>]); a delete here
   *  goes into .deleted/, except for a `required` spec, whose deleted file is put back from the other side. Only what
   *  the listing says changed is read; a failing file skips only itself.
   *  -> what went wrong, or null. */
  async folder(on: string, base: any, spec: FolderSpec): Promise<string | null> {
    const host = this.host.hostNode!.id, { dir, rel: at, pattern: ours } = spec, sh = spec.sh || PLAIN_SH;
    // the role files were once kept as a flat name -> text map: carry it over, so an install made here since is not
    // taken for the host's (null entries were a delete that never synced). Any other shape of base starts over.
    const plain = (x: any) => !!x && typeof x === "object" && !Array.isArray(x);
    const old = base[spec.key];
    if (spec.legacyFlat && plain(old) && !("host" in old) && !("files" in old)) {
      base[spec.key] = { host, files: Object.fromEntries(Object.entries(old).filter(([, v]) => typeof v === "string")) };
    }
    const b = base[spec.key];
    base[spec.key] = { host, files: plain(b) && b.host === host && plain(b.files) ? Object.fromEntries(Object.entries(b.files).filter(([, v]) => typeof v === "string")) : {} };
    const known: Record<string, string> = base[spec.key].files;
    const theirs = new Map([...(await this.list(on, spec))].filter(([f]) => ours.test(f)));
    if (theirs.size === 0 && Object.keys(known).length > 1) {
      return `the serving machine lists none of the ${Object.keys(known).length} ${spec.noun} it had: none synced until it has them again`;
    }
    const here = existsSync(dir) ? readdirSync(dir).filter((f) => ours.test(f)) : [];
    const failed: string[] = [];
    for (const f of new Set([...here, ...theirs.keys(), ...Object.keys(known).filter((k) => ours.test(k))])) {
      try {
        const path = join(dir, f), rel = `${at}/${f}`;
        const was = known[f];
        const mineT = existsSync(path) ? readFileSync(path, "utf8") : null;
        const h = theirs.get(f);
        const theirsT = h === undefined ? null : was !== undefined && h === sha(was) ? was : mineT !== null && h === sha(mineT) ? mineT : await this.read(on, rel, sh);
        const next = pickFile(was, mineT, theirsT, f in known);
        if (mineT !== null && next !== mineT && mineT !== was && next !== null) writeAtomic(fresh(join(dir, `.${f}.conflict-`)), mineT);
        if (next === null && spec.required && (mineT ?? theirsT) !== null) {
          // a delete of a file every install needs is the other side's to undo, not to follow
          const back = (mineT ?? theirsT)!;
          if (mineT === null) writeAtomic(path, back); else await this.write(on, rel, back, sh);
          continue;
        }
        if (next === null) {
          if (mineT !== null) setAside(dir, f);
          if (theirsT !== null) await this.remove(on, rel, sh);
          delete known[f];
          continue;
        }
        if (next !== mineT) writeAtomic(path, next);
        if (next !== theirsT) await this.write(on, rel, next, sh);
        known[f] = next;
      } catch (e) {
        failed.push(`${f} (${(e as Error).message})`);
      }
    }
    return failed.length ? `couldn't sync ${spec.noun} ${failed.join(", ")}` : null;
  }

  folders(): FolderSpec[] {
    return [
      { key: "templates", dir: this.templatesHere(), rel: TPL_REL, sh: TPL_SH, list: TEMPLATES_LIST, pattern: TEMPLATE_FILE, required: true, legacyFlat: true, whileHeld: "wait", noun: "role instructions" },
      { key: "archetypes", dir: this.archetypesHere(), rel: ARCH_REL, sh: ARCH_SH, list: ARCHETYPES_LIST, pattern: ARCHETYPE_FILE, noun: "archetypes" },
    ];
  }

  start() { setInterval(() => void this.round(), 5000); }

  /** A file on the host (its home), or null when there is none; throws when it can't be read now. */
  private async read(on: string, rel: string, sh?: string): Promise<string | null> {
    if (rel === REL) {
      // the settings file wherever the host keeps it (its Ouroboros folders, or ~/.ouroboros on an older one)
      const r = await this.hub.call<{ code: number; stdout: string; stderr: string }>("machine.exec", { on, argv: ["sh", "-c", SH + '[ -e "$SHEP_SETTINGS" ] || exit 3; cat "$SHEP_SETTINGS"'], timeout: 20 }, 25_000);
      if (r.code === 3) return null;
      if (r.code !== 0) throw new Error("couldn't read the settings there");
      return Buffer.from(r.stdout ?? "", "base64").toString("utf8");
    }
    if (sh !== undefined) {
      const at = sh;
      const r = await this.hub.call<{ code: number; stdout: string; stderr: string }>("machine.exec", { on, argv: ["sh", "-c", at + '[ -e "$f" ] || exit 3; cat "$f"', "sh", rel], timeout: 20 }, 25_000);
      if (r.code === 3) return null;
      if (r.code !== 0) throw new Error(`couldn't read ${rel} there`);
      return Buffer.from(r.stdout ?? "", "base64").toString("utf8");
    }
    try { return (await this.hub.call<{ text: string }>("file.read", { path: rel, on }, 10_000)).text; }
    catch (err) { if ((err as any).kind === "not_found") return null; throw err; }
  }

  /** Writes a file on the host whole (a temporary file, then renamed: never half-written). */
  private async write(on: string, rel: string, text: string, sh?: string) {
    // a test never writes another machine's settings or templates
    this.guardRemote();
    const to = rel === REL ? SH + 'f="$SHEP_SETTINGS"; ' : sh ?? PLAIN_SH;
    const r = await this.hub.call<{ code: number }>("machine.exec", { on, argv: ["sh", "-c", to + 'mkdir -p "$(dirname "$f")" && umask 077 && cat > "$f.host-tmp" && mv "$f.host-tmp" "$f"', "sh", rel],
      input: Buffer.from(text).toString("base64"), timeout: 20 }, 25_000);
    if (r.code !== 0) throw new Error(`couldn't write ${rel} there`);
  }

  async round() {
    if (this.busy || this.host.serving() || !this.host.reachable()) return;
    const on = this.host.hubName();
    if (typeof on !== "string" || !this.host.hostNode) return;
    this.busy = true;
    try {
      const base = readJson(BASE) ?? {};
      const was = JSON.stringify(base);
      // the settings file
      const mine = readJson(settingsFile());
      const text = await this.read(on, REL);
      let theirsRaw: any = null;
      try { theirsRaw = text === null ? {} : JSON.parse(text); } catch { theirsRaw = undefined; }
      // either side half-written or broken: wait for the next round, never merge over it
      if (mine !== undefined && theirsRaw !== undefined) {
        const theirs = relocateSettings(theirsRaw, this.host.fromHost());
        const here = own(mine ?? {});
        // the first round after a move: the host's own copy wins where both say something; a pushed copy there (no move
        // yet) is no truth, so this machine's goes in
        const merged = merge3(base.settings ?? ("pushed_from" in theirsRaw ? {} : theirs), here, theirs);
        if (!same(merged, here)) writeAtomic(writableSettings(), JSON.stringify({ ...merged, version: 1 }, null, 2) + "\n");
        const out = relocateSettings(merged, this.host.toHost());
        if (!same(out, own(theirsRaw)) || "pushed_from" in theirsRaw) await this.write(on, REL, JSON.stringify({ ...out, version: 1 }, null, 2) + "\n");
        base.settings = merged;
      }
      // the role instructions and the person's archetypes: each folder its own step, so one that fails never holds up the rest
      const errs: string[] = [];
      for (const spec of this.folders()) {
        // read after the settings step, so a hold that began during it counts
        if (spec.whileHeld && this.held()) { errs.push(`the ${spec.noun} wait for the installer's hold to end: run \`ouroboros doctor\``); continue; }
        try { const e = await this.folder(on, base, spec); if (e) errs.push(e); } catch (e) { errs.push((e as Error).message); }
      }
      const archErr = errs.length ? errs.join("; ") : null;
      if (JSON.stringify(base) !== was) writeAtomic(BASE, JSON.stringify(base) + "\n");
      this.note(archErr);
    } catch (err) {
      this.note((err as Error).message);
    } finally {
      this.busy = false;
    }
  }

  /** A move starts over: the host's copy is the truth for the first round. */
  static forget() { try { writeFileSync(BASE, "{}\n"); } catch {} }
}
