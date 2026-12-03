// ouroboros-mcp --wrap: an agent's start command with each of its stdio MCP servers put behind ouroboros-mcp, so MCP Apps views
// show for servers a folder brings too (a project .mcp.json or .codex/config.toml that `flowbound init` and the like
// write, under the same name as the person's own wrapped one, which then wins). Ouroboros's starts (ouroboros-task's
// tasks, the service's Assistants and restarts) run it on the agent's machine, in its folder, just before the agent
// starts. Only the agents' own documented launch options; no file in the person's folders is changed:
//   - Claude Code: `--mcp-config <file>` with the folder's .mcp.json servers wrapped (a server given there wins over the
//     folder's of the same name; checked with Claude Code 2.1.332). Only servers the person approved (the settings'
//     enabledMcpjsonServers / enableAllProjectMcpServers, never disabledMcpjsonServers): an unapproved one stays for
//     Claude Code to ask about. Never ~/.claude.json (it holds the sign-in too): servers added there with `claude mcp
//     add` stay as the person added them.
//   - Claude Code plugins: a plugin's own servers (`plugin:<plugin>:<server>`, tools mcp__plugin_<plugin>_<server>__…)
//     can't be given again under that name with --mcp-config, so the plugin itself is: `--plugin-dir <copy>`, a
//     session-only copy that Claude Code's docs say replaces the installed plugin of the same manifest name
//     (plugins/loading.md, "Name conflicts"): every file of it linked to the plugin's own, only its manifest written
//     with its stdio servers behind ouroboros-mcp. The plugins and servers come from Claude Code itself (`claude plugin list
//     --json`, in the folder). Only the person's own installs (user or local scope) it has on here, never one with saved
//     options (userConfig) or its own data folder (${CLAUDE_PLUGIN_DATA}): the copy's id differs, so those wouldn't
//     carry over, and such a plugin stays as it is. Checked with Claude Code 2.1.332.
//   - Codex: its own `codex mcp list --json` (user and trusted project config, as Codex merges them, and its plugins'
//     servers) for each server, then `-c mcp_servers.<name>.command=… -c mcp_servers.<name>.args=…`: only command and
//     args change, its env, cwd and the rest stay from the config. A plugin's server (see wrapCodex) gets its env and
//     cwd given the same way.
// A folder's HTTP server for Claude Code goes behind `ouroboros-mcp <name> --url <address>` only when it needs no sign-in
// (openHttp): one that does stays the agent's. Codex can't: a -c can't take a server's url away (Codex 0.172 refuses a
// stdio server with a url), so its HTTP servers stay as they are.
// The managed set (docs/mcp-apps.md): the settings file's `mcp` section, MCP servers Ouroboros itself gives agents, the
// same on every machine (the settings sync carries it). Given by the same launch options: Claude Code's generated
// --mcp-config file (beside the folder's wrapped servers; one of the same name loses to it, never to the person's own
// --mcp-config), Codex's -c mcp_servers.<name>.*. Who gets it: a Guide (OUROBOROS_ROLE=guide), a worker or helper only
// when its archetype's `mcp:` says (OUROBOROS_MCP_SET) and the section's scope isn't "guides"; a reviewer never. stdio
// servers go behind ouroboros-mcp unless `wrap: false`; an HTTP one is given as it is (the agent signs in; a token only
// ever by its environment variable's name). Nothing under a company policy, as for the rest.
// Never twice (a server already behind ouroboros-mcp stays), never an SSE server, the same name (the same tools),
// the same command, args and env behind ouroboros-mcp. A wrap from an earlier start (a restart keeps the old flags) is
// taken out first. Off (Settings › Plugins › MCP Apps, or `ouroboros-mcp --switch off` the service sends to other
// machines): the command as it was, without an earlier wrap. Anything that fails: the command as it was.
// Node's own modules only: this ships in web/dist/ouroboros-mcp.mjs (gateway.ts).
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, statSync, symlinkSync, writeFileSync, chmodSync, utimesSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";
import { urlRefused } from "./http.ts";

export type WrapOpts = {
  cwd: string;
  home: string;
  /** what the wrapped server runs: this ouroboros-mcp */
  self: string;
  /** where the --mcp-config files go (0700, each 0600: a server's env may hold a key) */
  dir: string;
  /** runs a command in a folder (codex mcp list, claude plugin list): its exit code and output */
  run?: (argv: string[], cwd: string) => { code: number; stdout: string };
  /** whether an HTTP server answers with no sign-in (ouroboros-mcp --probe): only then does it go behind ouroboros-mcp */
  probe?: (url: string) => boolean;
  /** where the company's own agent policy lives (Claude Code's managed-mcp.json and managed-settings.json, Codex's
   *  requirements.toml): tests point it elsewhere */
  managed?: { claude: string; codex: string };
  /** who this start is for (OUROBOROS_ROLE): guide, worker, helper or reviewer; none given: no managed set */
  role?: string;
  /** the archetype's `mcp:` for a worker or helper (OUROBOROS_MCP_SET): all, none, guides or names joined by commas */
  mcpPolicy?: string;
  /** the settings file's `mcp` section */
  mcpSet?: unknown;
  /** says why a managed server isn't given (stderr by default: the shell lines drop it, a person running the wrap reads it) */
  note?: (why: string) => void;
  /** whether MCP Apps is on here: off, the folder's servers and plugins stay as they are and the set goes without ouroboros-mcp */
  apps?: boolean;
};

/** The company-wide policy folders: Claude Code's managed settings and Codex's system config */
export const MANAGED = {
  claude: process.platform === "darwin" ? "/Library/Application Support/ClaudeCode" : "/etc/claude-code",
  codex: "/etc/codex",
};

/** Whether a company policy decides the agent's MCP servers. Then nothing is wrapped: a managed-mcp.json is the only
 *  servers Claude Code runs (no --mcp-config of ours), and an allow or deny list (Claude Code's allowedMcpServers /
 *  deniedMcpServers, Codex's requirements.toml mcp_servers) may match a server by its command, which ouroboros-mcp would
 *  change, so the server would be blocked. */
export function companyRules(agent: "claude" | "codex", o: WrapOpts): boolean {
  const m = o.managed ?? MANAGED;
  if (agent === "claude") {
    if (existsSync(join(m.claude, "managed-mcp.json"))) return true;
    const s = readJson(join(m.claude, "managed-settings.json"));
    return !!s && (s.allowedMcpServers !== undefined || s.deniedMcpServers !== undefined);
  }
  try { return /^\s*\[\s*mcp_servers\b/m.test(readFileSync(join(m.codex, "requirements.toml"), "utf8")); } catch { return false; }
}

/** A managed-set server's startup_timeout_sec in Codex: a value of its own, ending the block of flags a start put in, so a
 *  restart takes out that block (and never a server of the person's) */
const MANAGED_MARK = "30.25";

const NAME = /^\w[\w.-]{0,63}$/;   // ouroboros-mcp's own rule for a server's name (gateway.ts main)
const isOuroborosMcp = (w: unknown) => typeof w === "string" && /^ouroboros-mcp(\.mjs)?$/.test(basename(w));

/** Whether a server's command already runs ouroboros-mcp (directly, or after env, a shell or npx) */
export function alreadyWrapped(command: unknown, args: unknown): boolean {
  return isOuroborosMcp(command) || (Array.isArray(args) && args.some((a) => isOuroborosMcp(a) || (typeof a === "string" && /(^|[\s/])ouroboros-mcp(\s|$)/.test(a))));
}

/** Where the agent's own word (claude, codex) is: the first word that is no flag and names one (core/agents.js agentAt) */
export function agentAt(argv: string[]): number {
  return argv.findIndex((a, i) => (i === 0 || !String(a).startsWith("-")) && /^(claude|codex)$/.test(basename(String(a))));
}

/** Words for sh, each single-quoted when it needs it: `eval "set -- $(ouroboros-mcp --wrap -- "$@")"` takes them back */
export function shellJoin(words: string[]): string {
  return words.map((w) => (/^[\w@%+=:,./-]+$/.test(w) ? w : `'${w.replace(/'/g, `'\\''`)}'`)).join(" ");
}

/** The command with any wrap an earlier start added taken out (a restart keeps the agent's old flags) */
export function unwrap(argv: string[], dir: string): string[] {
  const at = agentAt(argv);
  if (at < 0) return argv;
  const head = argv.slice(0, at + 1), rest = argv.slice(at + 1);
  const ours = (v: string) => resolve(v).startsWith(resolve(dir) + "/");
  if (basename(argv[at]) === "claude") {
    const out: string[] = [];
    for (let i = 0; i < rest.length; i++) {
      if (rest[i] === "--mcp-config" && i + 1 < rest.length && ours(rest[i + 1])) { i++; continue; }
      if (rest[i].startsWith("--mcp-config=") && ours(rest[i].slice(13))) continue;
      if (rest[i] === "--plugin-dir" && i + 1 < rest.length && ours(rest[i + 1])) { i++; continue; }
      if (rest[i].startsWith("--plugin-dir=") && ours(rest[i].slice(13))) continue;
      out.push(rest[i]);
    }
    return [...head, ...out];
  }
  // codex: -c mcp_servers.<name>.command="…ouroboros-mcp…" and that name's -c mcp_servers.<name>.args=[…]
  // and a managed-set server's, which carries MANAGED_MARK
  const key = (v: string) => v.match(/^mcp_servers\.("[^"]*"|[\w-]+)\.(command|args|env|env_vars|cwd|url|bearer_token_env_var|startup_timeout_sec|tool_timeout_sec)=/);
  const names = new Set<string>();
  const cOf = (i: number) => ((rest[i] === "-c" || rest[i] === "--config") && i + 1 < rest.length ? key(rest[i + 1]) : null);
  for (let i = 0; i < rest.length - 1; i++) {
    const m = cOf(i);
    if (m && m[2] === "command" && /ouroboros-mcp/.test(rest[i + 1])) names.add(m[1]);
  }
  // the managed set's blocks: only in the run of -c right after the agent word (a plugin's, then ours), each in the shape
  // wrapCodex gives and ending in the marker; the person's own flags come after, whatever they hold
  const drop = new Set<number>();
  const SHAPE = /^(command,args,(env_vars,)?|url,(bearer_token_env_var,)?)startup_timeout_sec$/;
  for (let i = 0; cOf(i); ) {
    const start = i, name = cOf(i)![1], keys: string[] = [];
    for (; cOf(i)?.[1] === name; i += 2) keys.push(cOf(i)![2]);
    if (names.has(name)) continue;
    if (!SHAPE.test(keys.join(",")) || !rest[i - 1].endsWith(`=${MANAGED_MARK}`)) break;
    for (let j = start; j < i; j++) drop.add(j);
  }
  if (!names.size && !drop.size) return argv;
  const out: string[] = [];
  for (let i = 0; i < rest.length; i++) {
    if (drop.has(i)) continue;
    const m = cOf(i);
    if (m && names.has(m[1])) { i++; continue; }
    out.push(rest[i]);
  }
  return [...head, ...out];
}

function readJson(path: string): any {
  try { return JSON.parse(readFileSync(path, "utf8")); } catch { return null; }
}
const strings = (v: unknown) => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);

/** A flag's values in argv (--x v and --x=v) */
function values(argv: string[], flag: string): string[] {
  const out: string[] = [];
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === flag && i + 1 < argv.length) out.push(argv[++i]);
    else if (argv[i].startsWith(flag + "=")) out.push(argv[i].slice(flag.length + 1));
  }
  return out;
}

/** The folder's .mcp.json servers, as Claude Code finds them: from the folder up, the nearest file's entry winning */
export function projectServers(cwd: string): Record<string, any> {
  const out: Record<string, any> = {};
  for (let d = resolve(cwd); ; d = dirname(d)) {
    const s = readJson(join(d, ".mcp.json"))?.mcpServers;
    if (s && typeof s === "object") for (const [k, v] of Object.entries(s)) if (!(k in out)) out[k] = v;
    if (dirname(d) === d) break;
  }
  return out;
}

/** Which of the folder's .mcp.json servers the person approved, from Claude Code's settings files (user, then the
 *  folder's and its parents' .claude/settings.json and settings.local.json) and the --settings it starts with */
export function approval(cwd: string, home: string, argv: string[]): (name: string) => boolean {
  const all: any[] = [readJson(join(home, ".claude", "settings.json"))];
  for (let d = resolve(cwd); ; d = dirname(d)) {
    all.push(readJson(join(d, ".claude", "settings.json")), readJson(join(d, ".claude", "settings.local.json")));
    if (dirname(d) === d) break;
  }
  for (const s of values(argv, "--settings")) {
    try { all.push(JSON.parse(s)); } catch { all.push(readJson(resolve(cwd, s.replace(/^~(?=\/)/, home)))); }
  }
  const on = new Set<string>(), off = new Set<string>();
  let every = false;
  for (const s of all) {
    if (!s || typeof s !== "object") continue;
    if (s.enableAllProjectMcpServers === true) every = true;
    for (const n of strings(s.enabledMcpjsonServers)) on.add(n);
    for (const n of strings(s.disabledMcpjsonServers)) off.add(n);
  }
  return (name) => !off.has(name) && (every || on.has(name));
}

/** The servers the person gave the agent themselves (--mcp-config files or JSON): left as they are */
function ownConfigNames(argv: string[], cwd: string): Set<string> {
  const out = new Set<string>();
  for (const v of values(argv, "--mcp-config")) {
    let j: any = null;
    try { j = JSON.parse(v); } catch { j = readJson(resolve(cwd, v)); }
    for (const k of Object.keys(j?.mcpServers ?? {})) out.add(k);
  }
  return out;
}

function runner(o: WrapOpts) {
  return o.run ?? ((a: string[], c: string) => {
    const r = spawnSync(a[0], a.slice(1), { cwd: c, env: process.env, encoding: "utf8", timeout: 20_000, stdio: ["ignore", "pipe", "ignore"] });
    return { code: r.status ?? 1, stdout: r.stdout ?? "" };
  });
}

/** A plugin server's name for ouroboros-mcp: the one Claude Code puts in its tools' names (mcp__plugin_<plugin>_<server>__…),
 *  so the chat finds its calls */
export const pluginServerName = (plugin: string, server: string) => `plugin_${plugin}_${server}`.replace(/[^A-Za-z0-9_-]/g, "_");

/** The plugins' --plugin-dir copies with their stdio servers behind ouroboros-mcp (see the top of this file) */
function pluginDirs(argv: string[], at: number, o: WrapOpts): string[] {
  if (["--bare", "--safe-mode"].some((f) => argv.includes(f))) return [];
  const r = runner(o)([argv[at], "plugin", "list", "--json"], o.cwd);
  if (r.code !== 0) return [];
  let list: any[] = [];
  try { list = JSON.parse(r.stdout); } catch { return []; }
  // a plugin the agent starts with off (--settings), or one it's given as a --plugin-dir already: left alone
  const off = new Set<string>(), given = new Set<string>();
  for (const v of values(argv, "--settings")) {
    let j: any = null;
    try { j = JSON.parse(v); } catch { j = readJson(resolve(o.cwd, v.replace(/^~(?=\/)/, o.home))); }
    for (const [id, on] of Object.entries(j?.enabledPlugins ?? {})) if (on === false) off.add(id);
  }
  for (const v of values(argv, "--plugin-dir")) {
    const n = readJson(join(resolve(o.cwd, v), ".claude-plugin", "plugin.json"))?.name;
    if (typeof n === "string") given.add(n);
  }
  const out: string[] = [];
  for (const p of Array.isArray(list) ? list : []) {
    try {
      const dir = pluginCopy(p, off, given, o);
      if (dir) out.push("--plugin-dir", dir);
    } catch {}
  }
  return out;
}

function pluginCopy(p: any, off: Set<string>, given: Set<string>, o: WrapOpts): string | null {
  const id = p?.id;
  if (typeof id !== "string" || p.enabled !== true || off.has(id) || !["user", "local"].includes(p.scope)) return null;
  if (/@(inline|builtin|synced|skills-dir)$/.test(id)) return null;
  const root = typeof p.readFromFolder === "string" && p.readFromFolder ? p.readFromFolder : p.installPath;
  if (typeof root !== "string" || !root) return null;
  const manifestText = readFileSync(join(root, ".claude-plugin", "plugin.json"), "utf8");
  const manifest = JSON.parse(manifestText);
  const name = manifest?.name;
  if (typeof name !== "string" || !NAME.test(name) || given.has(name)) return null;
  if (manifest.userConfig && Object.keys(manifest.userConfig).length) return null;
  if (manifest.mcpServers !== undefined && (typeof manifest.mcpServers !== "object" || Array.isArray(manifest.mcpServers))) return null;
  const read = (f: string) => { try { return readFileSync(join(root, f), "utf8"); } catch { return ""; } };
  if (/CLAUDE_PLUGIN_DATA|user_config/.test(manifestText + read(".mcp.json") + read(join("hooks", "hooks.json")))) return null;
  const listed = p.mcpServers && typeof p.mcpServers === "object" ? p.mcpServers : {};
  const servers: Record<string, any> = {};
  let wrapped = 0;
  for (const [k, s] of Object.entries<any>(listed)) {
    if (!s || typeof s !== "object") continue;
    servers[k] = s;
    const ownName = pluginServerName(name, k);
    if (s.type === "http" && NAME.test(ownName) && openHttp(s, o)) { servers[k] = { type: "stdio", command: o.self, args: [ownName, "--url", s.url] }; wrapped++; continue; }
    if (!NAME.test(ownName) || (s.type ?? "stdio") !== "stdio" || typeof s.command !== "string" || !s.command || alreadyWrapped(s.command, s.args)) continue;
    servers[k] = { ...s, command: o.self, args: [ownName, "--", s.command, ...strings(s.args)] };
    wrapped++;
  }
  if (!wrapped) return null;
  // the copy: the plugin's own files linked, its manifest with the servers behind ouroboros-mcp (a manifest server
  // replaces a .mcp.json one of the same name), named by what's in it, so a start reuses the last one
  const text = JSON.stringify({ ...manifest, mcpServers: servers }, null, 2) + "\n";
  const entries = readdirSync(root).filter((e) => e !== ".claude-plugin").sort();
  const meta = readdirSync(join(root, ".claude-plugin")).filter((e) => e !== "plugin.json").sort();
  const key = createHash("sha256").update(JSON.stringify([id, root, text, entries, meta])).digest("hex").slice(0, 32);
  const base = join(o.dir, "plugins");
  const dir = join(base, key, name);
  if (existsSync(join(dir, ".claude-plugin", "plugin.json"))) return dir;
  mkdirSync(base, { recursive: true, mode: 0o700 });
  try { chmodSync(o.dir, 0o700); } catch {}
  const tmp = join(base, `.${key}-${process.pid}`);
  rmSync(tmp, { recursive: true, force: true });
  mkdirSync(join(tmp, name, ".claude-plugin"), { recursive: true, mode: 0o700 });
  for (const e of entries) symlinkSync(join(root, e), join(tmp, name, e));
  for (const e of meta) symlinkSync(join(root, ".claude-plugin", e), join(tmp, name, ".claude-plugin", e));
  writeFileSync(join(tmp, name, ".claude-plugin", "plugin.json"), text, { mode: 0o600 });
  try { renameSync(tmp, join(base, key)); } catch { rmSync(tmp, { recursive: true, force: true }); }
  return existsSync(join(dir, ".claude-plugin", "plugin.json")) ? dir : null;
}

/** A folder's HTTP server that needs no sign-in: nothing of a sign-in in its entry (no headers, headersHelper or
 *  oauth, no ${VAR} or query in its address) and it answers an initialize with none (probe). Any other stays the
 *  agent's: it signs in itself, and ouroboros-mcp never sees a token. */
function openHttp(s: any, o: WrapOpts): boolean {
  if (typeof s.url !== "string" || /\$\{/.test(s.url) || urlRefused(s.url)) return false;
  if (s.headers !== undefined || s.headersHelper !== undefined || s.oauth !== undefined) return false;
  const probe = o.probe ?? ((url: string) => spawnSync(o.self, ["--probe", url], { env: process.env, stdio: "ignore", timeout: 8000 }).status === 0);
  try { return probe(s.url); } catch { return false; }
}

type Managed = { name: string; words: string[]; envRefs?: string[]; url?: string; bearer?: string };

/** A managed server's name: word characters and dashes (a dot splits Codex's -c key) */
const MNAME = /^[\w-]{1,64}$/;
const REF = /^\$\{([A-Za-z_]\w*)\}$/;
const say = (o: WrapOpts, why: string) => (o.note ?? ((w: string) => process.stderr.write(`ouroboros-mcp: ${w}\n`)))(why);

/** The managed set this start gets (see the top of this file): [] for none. Entries that can't be used are skipped, each
 *  with a note: a secret never goes in an argument or the synced settings (env values are ${NAME} references to the
 *  environment, a url holds no user, password or query). */
export function managedServers(o: WrapOpts): Managed[] {
  const set = o.mcpSet as any, servers = set && typeof set === "object" ? set.servers : null;
  if (!servers || typeof servers !== "object" || Array.isArray(servers)) return [];
  const pol = (o.mcpPolicy ?? "").trim();
  let only: Set<string> | null = null;   // null: every server
  // a Guide gets the whole set: its archetype's mcp, and an OUROBOROS_MCP_SET it inherited, are not read
  if (o.role === "worker" || o.role === "helper") {
    if (set.scope === "guides" || !pol || pol === "none" || pol === "guides") return [];
    if (pol !== "all") only = new Set(pol.split(",").map((x) => x.trim()).filter(Boolean));
  } else if (o.role !== "guide") return [];
  const gateway = o.apps !== false;
  const out: Managed[] = [];
  for (const [name, s] of Object.entries<any>(servers)) {
    if (!s || typeof s !== "object" || (only && !only.has(name))) continue;
    if (!MNAME.test(name)) { say(o, `managed server "${name}" skipped: a name is letters, digits, _ and - only`); continue; }
    if (typeof s.url === "string" && s.url && !s.command) {
      let u: URL | null = null;
      try { u = new URL(s.url); } catch {}
      if (!u || !/^https?:$/.test(u.protocol) || u.username || u.password || u.search) { say(o, `managed server ${name} skipped: its url must be http(s) with no user, password or query (a key goes in bearerEnv)`); continue; }
      out.push({ name, words: [], url: s.url, ...(typeof s.bearerEnv === "string" && /^[A-Za-z_]\w*$/.test(s.bearerEnv) ? { bearer: s.bearerEnv } : {}) });
      continue;
    }
    if (typeof s.command !== "string" || !s.command) continue;
    // a folder to run in is `cd` first: neither agent's config is relied on for it
    let words = [s.command, ...strings(s.args)];
    if (typeof s.cwd === "string" && s.cwd) words = ["sh", "-c", 'cd "$0" && exec "$@"', s.cwd.replace(/^~(?=\/|$)/, o.home), ...words];
    const envRefs: string[] = [];
    for (const [k, v] of Object.entries<any>(s.env && typeof s.env === "object" ? s.env : {})) {
      const r = typeof v === "string" ? REF.exec(v) : null;
      if (r && r[1] === k) envRefs.push(k);
      else say(o, `managed server ${name}: env ${k} skipped, it isn't "\${${k}}" (a value would travel in an argument and the synced settings)`);
    }
    const behind = gateway && s.wrap !== false && !alreadyWrapped(words[0], words.slice(1));
    out.push({ name, words: behind ? [o.self, name, "--", ...words] : words, ...(envRefs.length ? { envRefs } : {}) });
  }
  return out;
}

/** The generated config files a day old or more, other than `keep`: a set that has changed leaves nothing of itself here.
 *  A file handed out again is touched (wrapClaude), so a running agent's is never a day old. */
function pruneOld(dir: string, keep: string) {
  try {
    for (const f of readdirSync(dir)) {
      const p = join(dir, f);
      if (p === keep || !f.endsWith(".json")) continue;
      try { if (Date.now() - statSync(p).mtimeMs > 86400_000) rmSync(p, { force: true }); } catch {}
    }
  } catch {}
}

function wrapClaude(argv: string[], at: number, o: WrapOpts): string[] {
  if (argv.includes("--strict-mcp-config")) return argv;   // only the servers it was given (a reviewer)
  if (companyRules("claude", o)) return argv;
  const apps = o.apps !== false;
  const plugins = apps ? pluginDirs(argv, at, o) : [];
  const mine = ownConfigNames(argv, o.cwd), ok = approval(o.cwd, o.home, argv);
  const servers: Record<string, any> = {};
  const given = managedServers(o).filter((m) => !mine.has(m.name));
  const givenNames = new Set(given.map((m) => m.name));
  for (const [name, s] of apps ? Object.entries(projectServers(o.cwd)) : []) {
    if (!s || typeof s !== "object" || !NAME.test(name) || mine.has(name) || givenNames.has(name) || !ok(name)) continue;
    if (s.type === "http" && openHttp(s, o)) { servers[name] = { type: "stdio", command: o.self, args: [name, "--url", s.url] }; continue; }
    if ((s.type ?? "stdio") !== "stdio" || typeof s.command !== "string" || !s.command) continue;
    if (alreadyWrapped(s.command, s.args)) continue;
    servers[name] = { ...s, command: o.self, args: [name, "--", s.command, ...strings(s.args)] };
  }
  for (const m of given) {
    servers[m.name] = m.url !== undefined
      ? { type: "http", url: m.url, ...(m.bearer ? { headers: { Authorization: `Bearer \${${m.bearer}}` } } : {}) }
      : { type: "stdio", command: m.words[0], args: m.words.slice(1), ...(m.envRefs ? { env: Object.fromEntries(m.envRefs.map((k) => [k, `\${${k}}`])) } : {}) };
  }
  if (!Object.keys(servers).length) return plugins.length ? [...argv.slice(0, at + 1), ...plugins, ...argv.slice(at + 1)] : argv;
  const text = JSON.stringify({ mcpServers: servers }, null, 2) + "\n";
  mkdirSync(o.dir, { recursive: true, mode: 0o700 });
  try { chmodSync(o.dir, 0o700); } catch {}
  const file = join(o.dir, `${createHash("sha256").update(text).digest("hex").slice(0, 32)}.json`);
  if (!existsSync(file)) writeFileSync(file, text, { mode: 0o600 });
  else { const now = new Date(); try { utimesSync(file, now, now); } catch {} }
  pruneOld(o.dir, file);
  return [...argv.slice(0, at + 1), "--mcp-config", file, ...plugins, ...argv.slice(at + 1)];
}

/** A TOML key part: bare when it can be */
const tomlKey = (k: string) => (/^[\w-]+$/.test(k) ? k : JSON.stringify(k));

function wrapCodex(argv: string[], at: number, o: WrapOpts): string[] {
  if (companyRules("codex", o)) return argv;
  const rest = argv.slice(at + 1);
  // the managed set, but not a server the person gave with their own -c
  const theirs = new Set<string>();
  for (let i = 0; i < rest.length - 1; i++) {
    const m = (rest[i] === "-c" || rest[i] === "--config") && rest[i + 1].match(/^mcp_servers\.("[^"]*"|[\w-]+)\./);
    if (m) theirs.add(m[1].replace(/^"|"$/g, ""));
  }
  // the config it starts with: its own -c and --profile, and -C's folder
  const flags: string[] = [];
  let cwd = o.cwd;
  for (let i = 0; i < rest.length - 1; i++) {
    if (["-c", "--config", "-p", "--profile"].includes(rest[i])) flags.push(rest[i], rest[++i]);
    else if (rest[i] === "-C" || rest[i] === "--cd") cwd = resolve(o.cwd, rest[++i]);
  }
  const listed = (more: string[]): any[] | null => {
    const r = runner(o)([argv[at], ...more, ...flags, "mcp", "list", "--json"], cwd);
    if (r.code !== 0) return null;
    try { const l = JSON.parse(r.stdout); return Array.isArray(l) ? l : null; } catch { return null; }
  };
  const managed = managedServers(o).filter((m) => !theirs.has(m.name));
  if (o.apps === false && !managed.length) return argv;
  const list = listed([]);
  // a name Codex's own config already has, with the other transport, is a start it refuses ("url is not supported for
  // stdio"), and with the same one it would merge that config's env and cwd into ours: the config's server stays. Codex
  // not saying what it has: nothing is given (it can't be told apart).
  if (!list && managed.length) say(o, "the managed MCP set was not given: `codex mcp list` didn't answer, so a server of the same name there can't be ruled out");
  const have = new Set((list ?? []).map((s: any) => s?.name));
  const given: string[] = [], givenNames = new Set<string>();
  for (const m of list ? managed : []) {
    if (have.has(m.name)) { say(o, `managed server ${m.name} not given: Codex's own config already has a server of that name`); continue; }
    const k = `mcp_servers.${tomlKey(m.name)}`;
    givenNames.add(m.name);
    if (m.url !== undefined) given.push("-c", `${k}.url=${JSON.stringify(m.url)}`, ...(m.bearer ? ["-c", `${k}.bearer_token_env_var=${JSON.stringify(m.bearer)}`] : []));
    else {
      given.push("-c", `${k}.command=${JSON.stringify(m.words[0])}`, "-c", `${k}.args=${JSON.stringify(m.words.slice(1))}`);
      if (m.envRefs) given.push("-c", `${k}.env_vars=${JSON.stringify(m.envRefs)}`);   // by name: Codex reads the value itself
    }
    given.push("-c", `${k}.startup_timeout_sec=${MANAGED_MARK}`);
  }
  const withGiven = (more: string[]) => (given.length || more.length ? [...argv.slice(0, at + 1), ...more, ...given, ...argv.slice(at + 1)] : argv);
  if (o.apps === false) return withGiven([]);
  if (!list) return argv;
  // a plugin's servers (Codex plugins can carry them): the ones Codex lists only with its plugins on (`--disable
  // plugins`, a documented feature switch). -c for such a name is a new server in the config that replaces the
  // plugin's (one server, the same name), so it gets the plugin's env, env_vars and cwd too; one whose words hold a
  // ${…} only the plugin fills in (${PLUGIN_ROOT}) stays as it is. Codex too old to say: all as config servers.
  const own = listed(["--disable", "plugins"]);
  const fromConfig = new Map((own ?? []).map((s: any) => [s?.name, JSON.stringify(s?.transport)]));
  const add: string[] = [];
  for (const s of list) {
    const name = s?.name, t = s?.transport;
    if (typeof name !== "string" || !NAME.test(name) || givenNames.has(name) || s.enabled === false || t?.type !== "stdio" || typeof t.command !== "string" || !t.command) continue;
    if (alreadyWrapped(t.command, t.args)) continue;
    const plugin = own !== null && fromConfig.get(name) !== JSON.stringify(t);
    if (plugin && JSON.stringify(t).includes("${")) continue;
    const k = `mcp_servers.${tomlKey(name)}`;
    add.push("-c", `${k}.command=${JSON.stringify(o.self)}`, "-c", `${k}.args=${JSON.stringify([name, "--", t.command, ...strings(t.args)])}`);
    if (!plugin) continue;
    const env = t.env && typeof t.env === "object" ? Object.entries(t.env).filter(([, v]) => typeof v === "string") : [];
    if (env.length) add.push("-c", `${k}.env={ ${env.map(([e, v]) => `${tomlKey(e)} = ${JSON.stringify(v)}`).join(", ")} }`);
    if (strings(t.env_vars).length) add.push("-c", `${k}.env_vars=${JSON.stringify(strings(t.env_vars))}`);
    if (typeof t.cwd === "string" && t.cwd) add.push("-c", `${k}.cwd=${JSON.stringify(t.cwd)}`);
    for (const f of ["startup_timeout_sec", "tool_timeout_sec"]) if (typeof s[f] === "number") add.push("-c", `${k}.${f}=${s[f]}`);
  }
  return withGiven(add);
}

/** The agent's start command with its stdio MCP servers behind ouroboros-mcp (on: true), or without an earlier wrap (off) */
export function wrapArgv(argv: string[], o: WrapOpts, on = true): string[] {
  const clean = unwrap(argv, o.dir);
  const at = agentAt(clean);
  if (at < 0) return clean;
  try {
    const p = { ...o, apps: on };
    return basename(clean[at]) === "claude" ? wrapClaude(clean, at, p) : wrapCodex(clean, at, p);
  } catch {
    return clean;
  }
}
