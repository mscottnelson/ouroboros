import { expect, test } from "bun:test";
import { existsSync, lstatSync, mkdtempSync, mkdirSync, readFileSync, readdirSync, readlinkSync, statSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { wrapArgv, shellJoin, unwrap, alreadyWrapped, pluginServerName } from "./wrap.ts";
import { appsOn, cli } from "./gateway.ts";

const SELF = "/opt/herdr/bin/ouroboros-mcp";
function place() {
  const root = mkdtempSync(join(tmpdir(), "wrap-"));
  const home = join(root, "home"), repo = join(root, "repo"), dir = join(root, "data", "mcp-apps", "launch");
  mkdirSync(join(home, ".claude"), { recursive: true });
  mkdirSync(join(repo, ".claude"), { recursive: true });
  // no Claude Code here: `claude plugin list` fails, so no plugin is copied (the plugin tests give their own)
  const run = () => ({ code: 1, stdout: "" });
  return { root, home, repo, dir, o: { cwd: repo, home, self: SELF, dir, run } };
  return { root, home, repo, dir, o: { cwd: repo, home, self: SELF, dir, managed: { claude: join(root, "no-policy"), codex: join(root, "no-policy") } } };
}
const json = (p: string, v: unknown) => writeFileSync(p, JSON.stringify(v));
// what flowbound init writes: a plain server under the same name as the person's wrapped one, approved in the repo
function flowboundInit(repo: string) {
  json(join(repo, ".mcp.json"), { mcpServers: {
    flowbound: { type: "stdio", command: "npx", args: ["-y", "flowbound", "mcp"], env: { FLOWBOUND_KEY: "${FLOWBOUND_KEY}" } },
    remote: { type: "http", url: "https://mcp.example.com/mcp" },
    old: { command: "sse-thing", type: "sse", url: "https://x.example.com/sse" },
    mine: { command: "ouroboros-mcp", args: ["mine", "--", "node", "mine.js"] },
  } });
  json(join(repo, ".claude", "settings.json"), { enabledMcpjsonServers: ["flowbound", "remote", "old", "mine"] });
}
const configOf = (argv: string[]) => JSON.parse(readFileSync(argv[argv.indexOf("--mcp-config") + 1], "utf8")).mcpServers;

test("Claude: a folder's .mcp.json server goes behind ouroboros-mcp, same name, command, args and env", () => {
  const { repo, o, dir } = place();
  flowboundInit(repo);
  const out = wrapArgv(["claude", "--model", "opus", "hello"], o);
  expect(out.slice(0, 3)).toEqual(["claude", "--mcp-config", out[2]]);
  expect(out.slice(3)).toEqual(["--model", "opus", "hello"]);
  expect(out[2].startsWith(dir + "/")).toBe(true);
  // HTTP, SSE and an already wrapped one stay out: the folder's own entries go on for those
  expect(configOf(out)).toEqual({
    flowbound: { type: "stdio", command: SELF, args: ["flowbound", "--", "npx", "-y", "flowbound", "mcp"], env: { FLOWBOUND_KEY: "${FLOWBOUND_KEY}" } },
  });
  // a server's env may hold a key: only the person reads the file
  expect(statSync(out[2]).mode & 0o777).toBe(0o600);
  expect(statSync(dir).mode & 0o777).toBe(0o700);
  // nothing in the person's folder changed
  expect(JSON.parse(readFileSync(join(repo, ".mcp.json"), "utf8")).mcpServers.flowbound.command).toBe("npx");
});

test("Claude: found from a subfolder too, the nearest .mcp.json winning", () => {
  const { repo, o } = place();
  flowboundInit(repo);
  const sub = join(repo, "pkg", "a");
  mkdirSync(join(sub, ".claude"), { recursive: true });
  json(join(sub, ".mcp.json"), { mcpServers: { flowbound: { command: "node", args: ["near.js"] } } });
  expect(configOf(wrapArgv(["claude"], { ...o, cwd: sub })).flowbound.args).toEqual(["flowbound", "--", "node", "near.js"]);
});

test("Claude: a server the person hasn't approved, or disabled, is left for Claude Code to ask about", () => {
  const { repo, home, o } = place();
  flowboundInit(repo);
  json(join(repo, ".claude", "settings.json"), {});
  expect(wrapArgv(["claude"], o)).toEqual(["claude"]);
  // approved for every project server, by the person's own settings
  json(join(home, ".claude", "settings.json"), { enableAllProjectMcpServers: true });
  expect(Object.keys(configOf(wrapArgv(["claude"], o)))).toEqual(["flowbound"]);
  // disabled in the folder's local settings: never
  json(join(repo, ".claude", "settings.local.json"), { disabledMcpjsonServers: ["flowbound"] });
  expect(wrapArgv(["claude"], o)).toEqual(["claude"]);
  // approved in the --settings it starts with
  json(join(home, ".claude", "settings.json"), {});
  json(join(repo, ".claude", "settings.local.json"), {});
  const argv = ["claude", "--settings", JSON.stringify({ enabledMcpjsonServers: ["flowbound"] })];
  expect(Object.keys(configOf(wrapArgv(argv, o)))).toEqual(["flowbound"]);
});

test("Claude: --strict-mcp-config (a reviewer) and the person's own --mcp-config servers are left alone", () => {
  const { repo, root, o } = place();
  flowboundInit(repo);
  expect(wrapArgv(["claude", "--strict-mcp-config", "--mcp-config", "{}"], o)).toEqual(["claude", "--strict-mcp-config", "--mcp-config", "{}"]);
  json(join(root, "own.json"), { mcpServers: { flowbound: { command: "x" } } });
  expect(wrapArgv(["claude", "--mcp-config", join(root, "own.json")], o)).toEqual(["claude", "--mcp-config", join(root, "own.json")]);
});

test("never twice: a restart's old wrap is taken out before the new one, and MCP Apps off takes it out alone", () => {
  const { repo, o } = place();
  flowboundInit(repo);
  const once = wrapArgv(["claude", "--model", "opus"], o);
  expect(wrapArgv(once, o)).toEqual(once);
  expect(wrapArgv(once, o, false)).toEqual(["claude", "--model", "opus"]);
  expect(wrapArgv(["claude", "--model", "opus"], o, false)).toEqual(["claude", "--model", "opus"]);
  // a folder with no servers: as it was
  const bare = place();
  expect(wrapArgv(["claude", "-c"], bare.o)).toEqual(["claude", "-c"]);
});

test("not an agent's command: as it was", () => {
  const { repo, o } = place();
  flowboundInit(repo);
  expect(wrapArgv(["bash", "-lc", "make"], o)).toEqual(["bash", "-lc", "make"]);
});

// Codex: its own `codex mcp list --json`, as Codex merges user and (trusted) project config
const LIST = [
  { name: "flowbound", enabled: true, transport: { type: "stdio", command: "npx", args: ["-y", "flowbound", "mcp"], env: { A: "1" }, cwd: null } },
  { name: "wrapped", enabled: true, transport: { type: "stdio", command: "ouroboros-mcp", args: ["wrapped", "--", "node", "w.js"] } },
  { name: "web", enabled: true, transport: { type: "streamable_http", url: "https://mcp.example.com/mcp" } },
  { name: "sleepy", enabled: false, transport: { type: "stdio", command: "node", args: [] } },
  { name: "my.tool", enabled: true, transport: { type: "stdio", command: "/usr/bin/tool", args: ["--x", "it's"] } },
];
// own: what it lists with its plugins off (`--disable plugins`); by default the same, so no server is a plugin's
function codexRun(list: unknown, seen: { argv?: string[]; cwd?: string; off?: string[] } = {}, own: unknown = list) {
  return (argv: string[], cwd: string) => {
    if (argv[1] === "--disable") { seen.off = argv; return { code: 0, stdout: JSON.stringify(own) }; }
    seen.argv = argv; seen.cwd = cwd; return { code: 0, stdout: JSON.stringify(list) };
  };
}

test("Codex: each stdio server from its project config goes behind ouroboros-mcp with -c, its env and cwd untouched", () => {
  const { o, repo } = place();
  const seen: { argv?: string[]; cwd?: string; off?: string[] } = {};
  const out = wrapArgv(["codex", "--no-daemon", "-c", "model=\"gpt-6.2-sol\"", "-p", "work", "do it"], { ...o, run: codexRun(LIST, seen) });
  // it asked Codex itself, in the folder, with the config the agent starts with
  expect(seen).toEqual({ argv: ["codex", "-c", "model=\"gpt-6.2-sol\"", "-p", "work", "mcp", "list", "--json"], cwd: repo,
    off: ["codex", "--disable", "plugins", "-c", "model=\"gpt-6.2-sol\"", "-p", "work", "mcp", "list", "--json"] });
  expect(out).toEqual(["codex",
    "-c", `mcp_servers.flowbound.command="${SELF}"`, "-c", `mcp_servers.flowbound.args=["flowbound","--","npx","-y","flowbound","mcp"]`,
    "-c", `mcp_servers."my.tool".command="${SELF}"`, "-c", `mcp_servers."my.tool".args=["my.tool","--","/usr/bin/tool","--x","it's"]`,
    "--no-daemon", "-c", "model=\"gpt-6.2-sol\"", "-p", "work", "do it"]);
  // and again on a restart: the same, not twice
  expect(wrapArgv(out, { ...o, run: codexRun(LIST) })).toEqual(out);
  // off: the old wrap out, the rest kept
  expect(unwrap(out, o.dir)).toEqual(["codex", "--no-daemon", "-c", "model=\"gpt-6.2-sol\"", "-p", "work", "do it"]);
});

test("Codex: a resume keeps its subcommand after the overrides; Codex failing leaves it as it was", () => {
  const { o } = place();
  const out = wrapArgv(["codex", "resume", "abc"], { ...o, run: codexRun([LIST[0]]) });
  expect(out[0]).toBe("codex");
  expect(out.slice(-2)).toEqual(["resume", "abc"]);
  expect(wrapArgv(["codex"], { ...o, run: () => ({ code: 1, stdout: "" }) })).toEqual(["codex"]);
  expect(wrapArgv(["codex"], { ...o, run: () => ({ code: 0, stdout: "not json" }) })).toEqual(["codex"]);
});

test("already wrapped: ouroboros-mcp as the command, or after env or a shell", () => {
  expect(alreadyWrapped("ouroboros-mcp", [])).toBe(true);
  expect(alreadyWrapped("/home/x/.local/bin/ouroboros-mcp", [])).toBe(true);
  expect(alreadyWrapped("env", ["A=1", "ouroboros-mcp", "x", "--", "y"])).toBe(true);
  expect(alreadyWrapped("sh", ["-c", "exec ouroboros-mcp x -- y"])).toBe(true);
  expect(alreadyWrapped("npx", ["-y", "flowbound", "mcp"])).toBe(false);
});

test("sh words that eval gives back as they were", () => {
  const words = ["claude", "--settings", `{"a":"it's $HOME"}`, "two words", "plain"];
  const r = Bun.spawnSync(["sh", "-c", `eval "set -- $1"; printf '%s\\n' "$@"`, "sh", shellJoin(words)]);
  expect(r.stdout.toString().trimEnd().split("\n")).toEqual(words);
});

test("ouroboros-mcp --wrap obeys the switch: the settings' plugins_off and the service's --switch off", async () => {
  const { root, repo } = place();
  flowboundInit(repo);
  const data = join(root, "data"), settings = join(root, "settings.json");
  const env = { OUROBOROS_TASK_SETTINGS: settings };
  expect(appsOn(data, env, root)).toBe(true);
  json(settings, { everywhere: { plugins_off: ["mcp-apps"] } });
  expect(appsOn(data, env, root)).toBe(false);
  json(settings, { everywhere: { plugins_off: ["voice"] } });
  expect(appsOn(data, env, root)).toBe(true);
  const quiet = () => true;
  expect(await cli(["--switch", "off"], data, quiet)).toBe(0);
  expect(appsOn(data, env, root)).toBe(false);
  await cli(["--switch", "on"], data, quiet);
  expect(appsOn(data, env, root)).toBe(true);
  expect(await cli(["--switch", "maybe"], data, quiet)).toBe(2);
});

test("a Guide's template command: the agent's words through ouroboros-mcp --wrap, then exec'd", async () => {
  const { wrappedCommand } = await import("../../core/clean-env.js");
  const { startCommand } = await import("../spaces.ts");
  const home = mkdtempSync(join(tmpdir(), "wrap-home-"));
  const bin = join(home, ".local", "bin");
  mkdirSync(bin, { recursive: true });
  writeFileSync(join(bin, "claude"), '#!/bin/sh\necho "claude ran $*"\n', { mode: 0o755 });
  writeFileSync(join(bin, "ouroboros-mcp"), `#!/bin/sh\nshift 2; a=$1; shift; printf "%s --mcp-config '/x/a b.json'" "$a"; for w; do printf " %s" "$w"; done; echo\n`, { mode: 0o755 });
  // the context hooks' wrap first (core/clean-env.js HOOK_WRAP): a stand-in that marks the words it was given
  writeFileSync(join(bin, "ouroboros-task"), `#!/bin/sh\nshift 2; a=$1; shift; printf "%s --hooked" "$a"; for w; do printf " '%s'" "$w"; done; echo\n`, { mode: 0o755 });
  const sh = (cmd: string) => Bun.spawnSync(["sh", "-c", cmd], { env: { PATH: "/usr/bin:/bin", HOME: home } }).stdout.toString().trim();
  expect(sh(wrappedCommand("exec claude --model 'opus[1m]'"))).toBe("claude ran --mcp-config /x/a b.json --hooked --model opus[1m]");
  expect(startCommand("claude --model opus")).toBe(wrappedCommand("claude --model opus"));
  // anything but an agent's own command: as before
  expect(startCommand("my-agent --x")).not.toContain("ouroboros-mcp");
  // no ouroboros-mcp there: the agent as it was
  writeFileSync(join(bin, "ouroboros-mcp"), "#!/bin/sh\nexit 1\n", { mode: 0o755 });
  writeFileSync(join(bin, "ouroboros-task"), "#!/bin/sh\nexit 1\n", { mode: 0o755 });
  expect(sh(wrappedCommand("claude --model opus"))).toBe("claude ran --model opus");
});

// Claude Code plugins: what `claude plugin list --json` says, and the plugin's files where it says they are
function plugin(root: string, name: string, manifest: Record<string, unknown> = {}) {
  const at = join(root, "plugins", name);
  mkdirSync(join(at, ".claude-plugin"), { recursive: true });
  mkdirSync(join(at, "skills", "go"), { recursive: true });
  writeFileSync(join(at, "skills", "go", "SKILL.md"), "---\nname: go\n---\n");
  json(join(at, ".claude-plugin", "plugin.json"), { name, version: "1.0.0", ...manifest });
  json(join(at, ".claude-plugin", "marketplace.json"), { name: "m" });
  return at;
}
const BOARD = { command: "node", args: ["${CLAUDE_PLUGIN_ROOT}/server/board.mjs"], env: { KEY: "k" } };
function pluginRun(list: unknown[], seen: { argv?: string[]; cwd?: string } = {}) {
  return (argv: string[], cwd: string) => {
    if (argv.slice(1).join(" ") !== "plugin list --json") return { code: 1, stdout: "" };
    seen.argv = argv; seen.cwd = cwd;
    return { code: 0, stdout: JSON.stringify(list) };
  };
}
const dirOf = (argv: string[]) => argv[argv.indexOf("--plugin-dir") + 1];
const manifestOf = (argv: string[]) => JSON.parse(readFileSync(join(dirOf(argv), ".claude-plugin", "plugin.json"), "utf8"));

test("Claude plugin: a session copy of the plugin replaces it, its stdio server behind ouroboros-mcp under the tools' name", () => {
  const { root, repo, o, dir } = place();
  const at = plugin(root, "flowbound", { mcpServers: { flowbound: BOARD } });
  const seen: { argv?: string[]; cwd?: string } = {};
  const list = [{ id: "flowbound@flowbound", scope: "user", enabled: true, installPath: "/nowhere", readFromFolder: at,
    mcpServers: { flowbound: BOARD, web: { type: "http", url: "https://mcp.example.com/mcp" } } }];
  const out = wrapArgv(["claude", "--model", "opus"], { ...o, run: pluginRun(list, seen) });
  expect(seen).toEqual({ argv: ["claude", "plugin", "list", "--json"], cwd: repo });
  expect(out[0]).toBe("claude");
  expect(out.slice(-2)).toEqual(["--model", "opus"]);
  expect(dirOf(out).startsWith(dir + "/")).toBe(true);
  expect(dirOf(out).endsWith("/flowbound")).toBe(true);   // the same manifest name: it replaces the installed one
  const m = manifestOf(out);
  expect(m.name).toBe("flowbound");
  expect(m.version).toBe("1.0.0");
  // the same env and args (Claude Code fills in ${CLAUDE_PLUGIN_ROOT}); HTTP stays as it is
  expect(m.mcpServers.flowbound).toEqual({ command: SELF, args: ["plugin_flowbound_flowbound", "--", "node", "${CLAUDE_PLUGIN_ROOT}/server/board.mjs"], env: { KEY: "k" } });
  expect(m.mcpServers.web).toEqual({ type: "http", url: "https://mcp.example.com/mcp" });
  // the rest of the plugin is its own files, linked
  expect(readlinkSync(join(dirOf(out), "skills"))).toBe(join(at, "skills"));
  expect(readlinkSync(join(dirOf(out), ".claude-plugin", "marketplace.json"))).toBe(join(at, ".claude-plugin", "marketplace.json"));
  expect(lstatSync(join(dirOf(out), ".claude-plugin", "plugin.json")).isSymbolicLink()).toBe(false);
  expect(statSync(join(dirOf(out), ".claude-plugin", "plugin.json")).mode & 0o777).toBe(0o600);
  // the plugin's own files are untouched
  expect(JSON.parse(readFileSync(join(at, ".claude-plugin", "plugin.json"), "utf8")).mcpServers.flowbound).toEqual(BOARD);
  // a restart: the old copy out, the same one back, never two
  const again = wrapArgv(out, { ...o, run: pluginRun(list) });
  expect(again).toEqual(out);
  expect(again.filter((a) => a === "--plugin-dir").length).toBe(1);
  // MCP Apps off: the copy out, the installed plugin runs as it is
  expect(wrapArgv(out, { ...o, run: pluginRun(list) }, false)).toEqual(["claude", "--model", "opus"]);
});

test("Claude plugin: the tools' server name, as Claude Code writes it, so the chat finds the call", async () => {
  const { mcpTool } = await import("../../core/chat-log.js");
  const { serverKey } = await import("./records.ts");
  expect(pluginServerName("my-plugin", "database-tools")).toBe("plugin_my-plugin_database-tools");
  expect(pluginServerName("a.b", "c d")).toBe("plugin_a_b_c_d");
  // Claude Code's tool name for the flowbound plugin's flowbound server (checked with 2.1.332)
  const step = mcpTool("mcp__plugin_flowbound_flowbound__execute")!;
  expect(serverKey(step.server)).toBe(serverKey(pluginServerName("flowbound", "flowbound")));
  expect(step.tool).toBe("execute");
});

test("Claude plugin: already wrapped, HTTP only, off, not the person's own, saved options or data: left as it is", () => {
  const { root, o } = place();
  const at = plugin(root, "p", { mcpServers: { s: BOARD } });
  const row = { id: "p@m", scope: "user", enabled: true, installPath: at, mcpServers: { s: BOARD } };
  const none = (list: unknown[], argv = ["claude"]) => expect(wrapArgv(argv, { ...o, run: pluginRun(list) })).toEqual(argv);
  none([{ ...row, mcpServers: { s: { command: "ouroboros-mcp", args: ["s", "--", "node", "x.js"] } } }]);
  none([{ ...row, mcpServers: { s: { type: "http", url: "https://x.example.com/mcp" } } }]);
  none([{ ...row, enabled: false }]);
  none([{ ...row, scope: "project" }]);                // a repository's plugin: Claude Code asks about its servers itself
  none([{ ...row, id: "p@builtin" }]);
  none([row], ["claude", "--settings", JSON.stringify({ enabledPlugins: { "p@m": false } })]);
  none([row], ["claude", "--plugin-dir", at]);         // the person gives it as a --plugin-dir already
  none([row], ["claude", "--bare"]);
  const opts = plugin(root, "q", { userConfig: { key: { type: "string" } }, mcpServers: { s: BOARD } });
  none([{ ...row, id: "q@m", installPath: opts }]);
  const data = plugin(root, "r", { mcpServers: { s: { ...BOARD, env: { NODE_PATH: "${CLAUDE_PLUGIN_DATA}/node_modules" } } } });
  none([{ ...row, id: "r@m", installPath: data }]);
  none([{ ...row, installPath: join(root, "gone") }]);
  expect(existsSync(join(o.dir, "plugins"))).toBe(false);
});

test("Claude plugin: beside a folder's .mcp.json, both wraps; --strict-mcp-config, neither", () => {
  const { root, repo, o } = place();
  flowboundInit(repo);
  const at = plugin(root, "p", { mcpServers: { s: BOARD } });
  const run = pluginRun([{ id: "p@m", scope: "local", enabled: true, installPath: at, mcpServers: { s: BOARD } }]);
  const out = wrapArgv(["claude", "hi"], { ...o, run });
  expect(Object.keys(configOf(out))).toEqual(["flowbound"]);
  expect(manifestOf(out).mcpServers.s.command).toBe(SELF);
  expect(out.at(-1)).toBe("hi");
  expect(unwrap(out, o.dir)).toEqual(["claude", "hi"]);
  expect(wrapArgv(["claude", "--strict-mcp-config"], { ...o, run })).toEqual(["claude", "--strict-mcp-config"]);
});

test("Codex plugin: its server replaced by one behind ouroboros-mcp with the plugin's env, env_vars and cwd", () => {
  const { o } = place();
  const board = { name: "board", enabled: true, startup_timeout_sec: 20, tool_timeout_sec: null,
    transport: { type: "stdio", command: "node", args: ["/p/server/board.mjs"], env: { STANDIN_ENV: "kept", "A B": "x\"y" }, env_vars: ["PASS"], cwd: "/p" } };
  const rooted = { name: "rooted", enabled: true, transport: { type: "stdio", command: "node", args: ["${PLUGIN_ROOT}/s.mjs"], env: null, cwd: null } };
  const out = wrapArgv(["codex", "do it"], { ...o, run: codexRun([LIST[0], board, rooted], {}, [LIST[0]]) });
  expect(out).toEqual(["codex",
    "-c", `mcp_servers.flowbound.command="${SELF}"`, "-c", `mcp_servers.flowbound.args=["flowbound","--","npx","-y","flowbound","mcp"]`,
    "-c", `mcp_servers.board.command="${SELF}"`, "-c", `mcp_servers.board.args=["board","--","node","/p/server/board.mjs"]`,
    "-c", `mcp_servers.board.env={ STANDIN_ENV = "kept", "A B" = "x\\"y" }`, "-c", `mcp_servers.board.env_vars=["PASS"]`,
    "-c", `mcp_servers.board.cwd="/p"`, "-c", "mcp_servers.board.startup_timeout_sec=20",
    "do it"]);
  // a restart: the same, never twice; off: all of it out
  expect(wrapArgv(out, { ...o, run: codexRun([LIST[0], board, rooted], {}, [LIST[0]]) })).toEqual(out);
  expect(unwrap(out, o.dir)).toEqual(["codex", "do it"]);
  // Codex that can't list without its plugins: as before, command and args only
  const old = (argv: string[]) => (argv[1] === "--disable" ? { code: 2, stdout: "" } : { code: 0, stdout: JSON.stringify([board]) });
  expect(wrapArgv(["codex"], { ...o, run: old })).toEqual(["codex", "-c", `mcp_servers.board.command="${SELF}"`, "-c", `mcp_servers.board.args=["board","--","node","/p/server/board.mjs"]`]);
});

test("Claude: a folder's HTTP server goes behind ouroboros-mcp --url only when it needs no sign-in", () => {
  const { repo, o } = place();
  json(join(repo, ".mcp.json"), { mcpServers: {
    open: { type: "http", url: "http://127.0.0.1:7/mcp" },
    oauth: { type: "http", url: "https://wants-oauth.example.com/mcp" },
    header: { type: "http", url: "http://127.0.0.1:7/mcp", headers: { Authorization: "Bearer x" } },
    helper: { type: "http", url: "http://127.0.0.1:7/mcp", headersHelper: "get-token" },
    keyed: { type: "http", url: "http://127.0.0.1:7/mcp?connection=abc" },
    envurl: { type: "http", url: "http://127.0.0.1:7/${KEY}/mcp" },
    sse: { type: "sse", url: "http://127.0.0.1:7/sse" },
  } });
  json(join(repo, ".claude", "settings.json"), { enableAllProjectMcpServers: true });
  const probed: string[] = [];
  const out = wrapArgv(["claude"], { ...o, probe: (u) => { probed.push(u); return !u.includes("oauth"); } });
  expect(configOf(out)).toEqual({ open: { type: "stdio", command: SELF, args: ["open", "--url", "http://127.0.0.1:7/mcp"] } });
  // only an entry with nothing of a sign-in in it is even asked
  expect(probed.sort()).toEqual(["http://127.0.0.1:7/mcp", "https://wants-oauth.example.com/mcp"]);
});

test("A company policy decides the servers: nothing is wrapped", () => {
  const { root, repo, o } = place();
  flowboundInit(repo);
  const claude = join(root, "mc"), codex = join(root, "mx");
  mkdirSync(claude); mkdirSync(codex);
  const managed = { claude, codex };
  const list = () => ({ code: 0, stdout: JSON.stringify([{ name: "fb", enabled: true, transport: { type: "stdio", command: "npx", args: ["fb"] } }]) });
  expect(wrapArgv(["claude"], { ...o, managed })).not.toEqual(["claude"]);
  json(join(claude, "managed-settings.json"), { deniedMcpServers: [{ serverName: "x" }] });
  expect(wrapArgv(["claude"], { ...o, managed })).toEqual(["claude"]);
  writeFileSync(join(claude, "managed-settings.json"), "{}");
  json(join(claude, "managed-mcp.json"), { mcpServers: {} });
  expect(wrapArgv(["claude"], { ...o, managed })).toEqual(["claude"]);
  expect(wrapArgv(["codex"], { ...o, managed, run: list }).length).toBe(5);
  writeFileSync(join(codex, "requirements.toml"), "[mcp_servers.fb.identity]\ncommand = \"npx\"\n");
  expect(wrapArgv(["codex"], { ...o, managed, run: list })).toEqual(["codex"]);
});

// ---- the managed set: the MCP servers Ouroboros itself gives agents (docs/mcp-apps.md, "The managed set") -----------------
const SET = {
  servers: {
    notes: { command: "npx", args: ["-y", "notes-mcp"], env: { NOTES_KEY: "${NOTES_KEY}" } },
    raw: { command: "node", args: ["raw.js"], wrap: false },
    inplace: { command: "node", args: ["x.js"], cwd: "/srv/x" },
    docs: { url: "https://docs.example.com/mcp" },
    keyed: { url: "https://keyed.example.com/mcp", bearerEnv: "KEYED_TOKEN" },
  },
};
const MARK = "startup_timeout_sec=30.25";

test("managed set, Claude: a Guide gets one generated --mcp-config with every server, stdio ones behind ouroboros-mcp", () => {
  const { o, dir } = place();
  const out = wrapArgv(["claude", "--model", "opus"], { ...o, role: "guide", mcpSet: SET });
  expect(out.slice(0, 2)).toEqual(["claude", "--mcp-config"]);
  expect(out.slice(3)).toEqual(["--model", "opus"]);
  expect(out.filter((a) => a === "--mcp-config").length).toBe(1);
  expect(out[2].startsWith(dir + "/")).toBe(true);
  expect(configOf(out)).toEqual({
    notes: { type: "stdio", command: SELF, args: ["notes", "--", "npx", "-y", "notes-mcp"], env: { NOTES_KEY: "${NOTES_KEY}" } },
    raw: { type: "stdio", command: "node", args: ["raw.js"] },
    inplace: { type: "stdio", command: SELF, args: ["inplace", "--", "sh", "-c", 'cd "$0" && exec "$@"', "/srv/x", "node", "x.js"] },
    docs: { type: "http", url: "https://docs.example.com/mcp" },
    keyed: { type: "http", url: "https://keyed.example.com/mcp", headers: { Authorization: "Bearer ${KEYED_TOKEN}" } },
  });
  // env values may hold secrets: only the person reads the file
  expect(statSync(out[2]).mode & 0o777).toBe(0o600);
  expect(statSync(dir).mode & 0o777).toBe(0o700);
});

test("managed set, Claude: wins over a folder server of the same name, never over the person's own --mcp-config, beside the folder's others", () => {
  const { repo, o } = place();
  flowboundInit(repo);
  json(join(repo, ".mcp.json"), { mcpServers: { notes: { command: "old", args: [] }, flowbound: { command: "npx", args: ["f"] } } });
  json(join(repo, ".claude", "settings.json"), { enabledMcpjsonServers: ["notes", "flowbound"] });
  const own = join(repo, "own.json");
  json(own, { mcpServers: { docs: { command: "mine", args: [] } } });
  const out = wrapArgv(["claude", "--mcp-config", own], { ...o, role: "guide", mcpSet: SET });
  const gen = JSON.parse(readFileSync(out[out.indexOf("--mcp-config") + 1], "utf8")).mcpServers;
  expect(gen.notes.args).toEqual(["notes", "--", "npx", "-y", "notes-mcp"]);
  expect(gen.flowbound.args).toEqual(["flowbound", "--", "npx", "f"]);
  expect("docs" in gen).toBe(false);
});

test("managed set, Codex: -c pairs for each server, stdio behind ouroboros-mcp, a url server by its url, each marked", () => {
  const { o } = place();
  const out = wrapArgv(["codex", "do it"], { ...o, role: "guide", mcpSet: SET, run: codexRun([]) });
  expect(out).toEqual(["codex",
    "-c", `mcp_servers.notes.command="${SELF}"`, "-c", `mcp_servers.notes.args=["notes","--","npx","-y","notes-mcp"]`,
    "-c", `mcp_servers.notes.env_vars=["NOTES_KEY"]`, "-c", `mcp_servers.notes.${MARK}`,
    "-c", `mcp_servers.raw.command="node"`, "-c", `mcp_servers.raw.args=["raw.js"]`, "-c", `mcp_servers.raw.${MARK}`,
    "-c", `mcp_servers.inplace.command="${SELF}"`, "-c", `mcp_servers.inplace.args=["inplace","--","sh","-c","cd \\"$0\\" && exec \\"$@\\"","/srv/x","node","x.js"]`, "-c", `mcp_servers.inplace.${MARK}`,
    "-c", `mcp_servers.docs.url="https://docs.example.com/mcp"`, "-c", `mcp_servers.docs.${MARK}`,
    "-c", `mcp_servers.keyed.url="https://keyed.example.com/mcp"`, "-c", `mcp_servers.keyed.bearer_token_env_var="KEYED_TOKEN"`, "-c", `mcp_servers.keyed.${MARK}`,
    "do it"]);
});

test("managed set, Codex: a server on the person's own -c is left", () => {
  const { o } = place();
  const out = wrapArgv(["codex", "-c", 'mcp_servers.docs.url="https://mine.example.com"'], { ...o, role: "guide", mcpSet: SET, run: codexRun([]) });
  expect(out.filter((a) => a.startsWith("mcp_servers.docs.")).length).toBe(1);
  expect(out.some((a) => a.startsWith("mcp_servers.notes.command="))).toBe(true);
});

test("managed set, Codex: a name Codex's own config already has is never given again (another transport is a refused start); Codex failing to list gives nothing", () => {
  const { o } = place();
  const notes: string[] = [];
  // the config has notes as a url server, docs as a stdio one: the other transport, whichever way round
  const own = [{ name: "notes", enabled: true, transport: { type: "streamable_http", url: "https://x.example/mcp" } },
    { name: "docs", enabled: true, transport: { type: "stdio", command: "node", args: ["d.js"], env: {}, cwd: "/z" } }];
  for (const apps of [true, false]) {
    const seen: { argv?: string[]; cwd?: string } = {};
    const out = wrapArgv(["codex", "-C", "/work", "-c", 'model="x"', "hi"], { ...o, role: "guide", mcpSet: SET, run: codexRun(own, seen), note: (s: string) => notes.push(s) }, apps);
    expect(seen.argv).toEqual(["codex", "-c", 'model="x"', "mcp", "list", "--json"]);   // with the person's flags, as for the wrap
    expect(seen.cwd).toBe("/work");
    // (with the apps on, Codex's own stdio server docs is wrapped as any config server is: that is not ours, and has no marker)
    expect(out.some((a) => /^mcp_servers\.(notes|docs)\./.test(a) && (a.includes(".url=") || a.includes(MARK)))).toBe(false);
    expect(out.some((a) => a.startsWith("mcp_servers.raw.command="))).toBe(true);
  }
  expect(notes.some((n) => n.includes("notes") && n.includes("Codex"))).toBe(true);
  expect(wrapArgv(["codex"], { ...o, role: "guide", mcpSet: SET, run: () => ({ code: 1, stdout: "" }), note: () => {} })).toEqual(["codex"]);
});

test("managed set: a secret never travels in argv or a synced file: env values are ${NAME} references only, a url has no query or userinfo", () => {
  const { o } = place();
  const notes: string[] = [];
  const set = { servers: {
    refd: { command: "x", env: { A: "${A}", B: "plain-secret", C: "pre-${C}" } },
    leaky: { url: "https://u:p@h.example/mcp" },
    query: { url: "https://h.example/mcp?key=abc" },
    clean: { url: "https://h.example/mcp" },
  } };
  const note = (s: string) => notes.push(s);
  const claude = configOf(wrapArgv(["claude"], { ...o, role: "guide", mcpSet: set, note }));
  expect(Object.keys(claude)).toEqual(["refd", "clean"]);
  expect(claude.refd.env).toEqual({ A: "${A}" });
  const codex = wrapArgv(["codex"], { ...o, role: "guide", mcpSet: set, run: codexRun([]), note });
  expect(codex.join(" ")).not.toContain("plain-secret");
  expect(codex).toContain(`mcp_servers.refd.env_vars=["A"]`);
  expect(codex.some((a) => a.includes("abc") || a.includes("u:p"))).toBe(false);
  expect(notes.some((n) => n.includes("refd") && n.includes("B"))).toBe(true);
  expect(notes.some((n) => n.includes("leaky"))).toBe(true);
  expect(notes.some((n) => n.includes("query"))).toBe(true);
});

test("managed set: a name is word characters and dashes only (a dot splits Codex's -c key); a leading ~/ in a cwd is the home folder", () => {
  const { o, home } = place();
  const set = { servers: { "a.b": { command: "x" }, "ok-1": { command: "y", cwd: "~/proj" } } };
  const out = configOf(wrapArgv(["claude"], { ...o, role: "guide", mcpSet: set, note: () => {} }));
  expect(Object.keys(out)).toEqual(["ok-1"]);
  expect(out["ok-1"].args).toEqual(["ok-1", "--", "sh", "-c", 'cd "$0" && exec "$@"', join(home, "proj"), "y"]);
  expect(wrapArgv(["codex"], { ...o, role: "guide", mcpSet: { servers: { "a.b": { command: "x" } } }, run: codexRun([]), note: () => {} })).toEqual(["codex"]);
});

test("managed set, Codex: a restart takes out only the block it put in, never a server of the person's with the same timeout", () => {
  const { o } = place();
  const own = ["-c", "mcp_servers.mine.command=\"x\"", "-c", "mcp_servers.mine.startup_timeout_sec=5", "-c", "mcp_servers.alone." + MARK];
  const out = wrapArgv(["codex", ...own, "hi"], { ...o, role: "guide", mcpSet: { servers: { docs: { url: "https://d.example/mcp" } } }, run: codexRun([]), note: () => {} });
  expect(out.filter((a) => a.startsWith("mcp_servers.docs.")).length).toBe(2);
  expect(unwrap(out, o.dir)).toEqual(["codex", ...own, "hi"]);
});

test("managed set, Claude: a new generated file prunes old ones a day past, so what an old set held doesn't stay", () => {
  const { o, dir } = place();
  const first = wrapArgv(["claude"], { ...o, role: "guide", mcpSet: SET });
  const old = first[first.indexOf("--mcp-config") + 1];
  const aged = new Date(Date.now() - 3 * 86400_000);
  utimesSync(old, aged, aged);
  const next = wrapArgv(["claude"], { ...o, role: "guide", mcpSet: { servers: { docs: SET.servers.docs } } });
  const file = next[next.indexOf("--mcp-config") + 1];
  expect(existsSync(file)).toBe(true);
  expect(existsSync(old)).toBe(false);
  expect(readdirSync(dir).filter((f) => f.endsWith(".json")).length).toBe(1);
});

test("managed set, Codex: a restart never takes out the person's own block, even one ending in the same timeout", () => {
  const { o } = place();
  const set = { servers: { docs: { url: "https://d.example/mcp" } } };
  // their block after another flag of theirs, and one right after ours (a shape ours never has: cwd)
  for (const own of [["-c", 'model="x"', "-c", 'mcp_servers.own.url="https://o.example/mcp"', "-c", "mcp_servers.own." + MARK],
                     ["-c", 'mcp_servers.own.command="x"', "-c", 'mcp_servers.own.cwd="/o"', "-c", "mcp_servers.own." + MARK]]) {
    const out = wrapArgv(["codex", ...own, "hi"], { ...o, role: "guide", mcpSet: set, run: codexRun([]), note: () => {} });
    expect(out.filter((a) => a.startsWith("mcp_servers.docs.")).length).toBe(2);
    expect(unwrap(out, o.dir)).toEqual(["codex", ...own, "hi"]);
  }
});

test("managed set, Claude: a generated file handed out again counts as new, so another start's prune leaves it", () => {
  const { o } = place();
  const first = wrapArgv(["claude"], { ...o, role: "guide", mcpSet: SET });
  const file = first[first.indexOf("--mcp-config") + 1];
  const aged = new Date(Date.now() - 3 * 86400_000);
  utimesSync(file, aged, aged);
  const again = wrapArgv(["claude"], { ...o, role: "guide", mcpSet: SET });
  expect(again[again.indexOf("--mcp-config") + 1]).toBe(file);
  wrapArgv(["claude"], { ...o, role: "guide", mcpSet: { servers: { docs: SET.servers.docs } } });   // another set's start prunes
  expect(existsSync(file)).toBe(true);
});

test("managed set: ouroboros-mcp --wrap keeps its skip notes in the data folder (every start throws stderr away)", async () => {
  const { root, home } = place();
  const data = join(root, "data"), settings = join(root, "settings.json");
  json(settings, { mcp: { servers: { "a.b": { command: "x" } } } });
  const saved = { ...process.env };
  Object.assign(process.env, { OUROBOROS_TASK_SETTINGS: settings, OUROBOROS_MCP_MANAGED_CLAUDE: join(root, "none"), HOME: home, OUROBOROS_ROLE: "guide" });
  const err = process.stderr.write;
  process.stderr.write = (() => true) as any;
  try { expect(await cli(["--wrap", "--json", "--", "claude", "hi"], data, () => true)).toBe(0); }
  finally { process.stderr.write = err; delete process.env.OUROBOROS_ROLE; Object.assign(process.env, saved); }
  expect(readFileSync(join(data, "mcp-apps", "wrap.log"), "utf8")).toContain('managed server "a.b" skipped');
});

test("managed set: who gets it. A Guide, yes; a worker or helper only by its archetype; scope guides keeps it to Guides; none for no role or a reviewer", () => {
  const { o } = place();
  const names = (extra: Record<string, unknown>) => { const out = wrapArgv(["claude"], { ...o, mcpSet: SET, ...extra }); return out.includes("--mcp-config") ? Object.keys(configOf(out)) : []; };
  const all = Object.keys(SET.servers);
  expect(names({ role: "guide" })).toEqual(all);
  // a Guide's own archetype says nothing of it, and an OUROBOROS_MCP_SET it inherited is not read
  expect(names({ role: "guide", mcpPolicy: "none" })).toEqual(all);
  expect(names({ role: "guide", mcpPolicy: "notes,docs" })).toEqual(all);
  expect(names({ role: "worker" })).toEqual([]);
  expect(names({ role: "worker", mcpPolicy: "guides" })).toEqual([]);
  expect(names({ role: "worker", mcpPolicy: "none" })).toEqual([]);
  expect(names({ role: "worker", mcpPolicy: "all" })).toEqual(all);
  expect(names({ role: "helper", mcpPolicy: "docs" })).toEqual(["docs"]);
  expect(wrapArgv(["claude"], { ...o, role: "worker", mcpPolicy: "all", mcpSet: { ...SET, scope: "guides" } })).toEqual(["claude"]);
  expect(names({})).toEqual([]);
  expect(names({ role: "reviewer", mcpPolicy: "all" })).toEqual([]);
  // a missing or broken section changes nothing
  for (const bad of [undefined, null, {}, { servers: 5 }, { servers: { "bad name": { command: "x" }, none: {}, nourl: { url: 5 } } }]) {
    expect(wrapArgv(["claude"], { ...o, role: "guide", mcpSet: bad as any })).toEqual(["claude"]);
    expect(wrapArgv(["codex"], { ...o, role: "guide", mcpSet: bad as any, run: codexRun([]) })).toEqual(["codex"]);
  }
  // a reviewer's strict start stays strict
  expect(wrapArgv(["claude", "--strict-mcp-config"], { ...o, role: "guide", mcpSet: SET })).toEqual(["claude", "--strict-mcp-config"]);
});

test("managed set: a company policy folder means nothing is added", () => {
  const { root, o } = place();
  const claude = join(root, "pc"), codex = join(root, "px");
  mkdirSync(claude); mkdirSync(codex);
  json(join(claude, "managed-mcp.json"), { mcpServers: {} });
  writeFileSync(join(codex, "requirements.toml"), '[mcp_servers.fb.identity]\ncommand = "npx"\n');
  const policy = { ...o, role: "guide", mcpSet: SET, managed: { claude, codex } };
  expect(wrapArgv(["claude"], policy)).toEqual(["claude"]);
  expect(wrapArgv(["codex"], { ...policy, run: codexRun([]) })).toEqual(["codex"]);
});

test("managed set: a restart does not pile up flags, and a server dropped from the set goes", () => {
  const { o } = place();
  const claude = wrapArgv(["claude", "--model", "opus"], { ...o, role: "guide", mcpSet: SET });
  expect(wrapArgv(claude, { ...o, role: "guide", mcpSet: SET })).toEqual(claude);
  expect(wrapArgv(claude, { ...o, role: "guide" })).toEqual(["claude", "--model", "opus"]);
  const codex = wrapArgv(["codex", "-c", 'model="x"', "hi"], { ...o, role: "guide", mcpSet: SET, run: codexRun([]) });
  expect(wrapArgv(codex, { ...o, role: "guide", mcpSet: SET, run: codexRun([]) })).toEqual(codex);
  expect(unwrap(codex, o.dir)).toEqual(["codex", "-c", 'model="x"', "hi"]);
  const fewer = { servers: { docs: SET.servers.docs } };
  const again = wrapArgv(codex, { ...o, role: "guide", mcpSet: fewer, run: codexRun([]) });
  expect(again.some((a) => a.startsWith("mcp_servers.notes."))).toBe(false);
  expect(again.filter((a) => a.startsWith("mcp_servers.docs.")).length).toBe(2);
  expect(again.filter((a) => a === 'model="x"').length).toBe(1);
});

test("managed set: with MCP Apps off the set still goes, without the gateway, and the folder's servers stay as they were", () => {
  const { repo, o } = place();
  flowboundInit(repo);
  const out = wrapArgv(["claude"], { ...o, role: "guide", mcpSet: SET }, false);
  expect(configOf(out)).toEqual({
    notes: { type: "stdio", command: "npx", args: ["-y", "notes-mcp"], env: { NOTES_KEY: "${NOTES_KEY}" } },
    raw: { type: "stdio", command: "node", args: ["raw.js"] },
    inplace: { type: "stdio", command: "sh", args: ["-c", 'cd "$0" && exec "$@"', "/srv/x", "node", "x.js"] },
    docs: { type: "http", url: "https://docs.example.com/mcp" },
    keyed: { type: "http", url: "https://keyed.example.com/mcp", headers: { Authorization: "Bearer ${KEYED_TOKEN}" } },
  });
});

test("managed set, end to end: ouroboros-mcp --wrap reads OUROBOROS_ROLE, OUROBOROS_MCP_SET and the settings' mcp section", async () => {
  const { root, home } = place();
  const data = join(root, "data"), settings = join(root, "settings.json");
  json(settings, { mcp: SET });
  const saved = { ...process.env };
  const run = async (env: Record<string, string>) => {
    let out = "";
    Object.assign(process.env, { OUROBOROS_TASK_SETTINGS: settings, OUROBOROS_MCP_MANAGED_CLAUDE: join(root, "none"), HOME: home }, env);
    try { expect(await cli(["--wrap", "--json", "--", "claude", "hi"], data, (s) => { out += s; return true; })).toBe(0); }
    finally { for (const k of ["OUROBOROS_ROLE", "OUROBOROS_MCP_SET"]) delete process.env[k]; Object.assign(process.env, saved); }
    return JSON.parse(out) as string[];
  };
  const guide = await run({ OUROBOROS_ROLE: "guide" });
  expect(Object.keys(configOf(guide))).toEqual(Object.keys(SET.servers));
  expect(await run({ OUROBOROS_ROLE: "worker" })).toEqual(["claude", "hi"]);
  expect(Object.keys(configOf(await run({ OUROBOROS_ROLE: "worker", OUROBOROS_MCP_SET: "docs" })))).toEqual(["docs"]);
  expect(await run({})).toEqual(["claude", "hi"]);
});
