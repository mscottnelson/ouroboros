import { expect, test } from "bun:test";
import { mkdtempSync, mkdirSync, writeFileSync, readdirSync, readFileSync, chmodSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { execTemplate } from "./spaces.ts";

// #1051: a space's Assistant started from the web ran the stock template's `claude`, whatever Settings › Agents chose.
// A hub whose machine.exec runs here, with HOME a throwaway (its templates folder) and PATH only the CLIs given.
function machine(clis: string[], task?: string, command: string | null = "claude") {
  const home = mkdtempSync(join(tmpdir(), "shep-assistant-start-")), bin = join(home, "bin"), dir = join(home, ".config", "herdr-core", "templates");
  mkdirSync(bin); mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, "assistant.md"), `---\nname: assistant\ndescription: The Guide\n${command ? `command: ${command}\n` : ""}---\nYou are the Guide.\n`);
  for (const c of clis) { writeFileSync(join(bin, c), "#!/bin/sh\n"); chmodSync(join(bin, c), 0o755); }
  // a fake ouroboros-task there: what `archetypes guide --space <id> --json` answers (the space's Guide archetype)
  if (task !== undefined) { writeFileSync(join(bin, "ouroboros-task"), `#!/bin/sh\n${task}`); chmodSync(join(bin, "ouroboros-task"), 0o755); }
  const hub: any = {
    call: async (_: string, a: { argv: string[] }) => {
      // hermetic: where agents install system-wide (core/clean-env.js AGENT_PATH) left out, this VM has them there
      const argv = a.argv.map((x) => x.replace(":/opt/homebrew/bin:/usr/local/bin", ""));
      const p = Bun.spawnSync(argv, { env: { HOME: home, PATH: `${bin}:/usr/bin:/bin` } });
      const b64 = (x: Uint8Array) => Buffer.from(x).toString("base64");
      return { code: p.exitCode, stdout: b64(p.stdout), stderr: b64(p.stderr) };
    },
  };
  const made = () => readdirSync(dir).filter((f) => f.endsWith(".md") && f !== "assistant.md").map((f) => readFileSync(join(dir, f), "utf8"));
  return { hub, made };
}
const commandOf = (file: string) => /^command:(.*)$/m.exec(file)?.[1] ?? "";

test("the Guide runs the agent its settings choose, with its model, effort and permissions", async () => {
  const { hub, made } = machine(["codex"]);
  const t = await execTemplate(hub, "assistant", null, { agent: "codex", model: "gpt-5.5", effort: "high", fast: false, perm: "full" });
  const [file] = made();
  expect(commandOf(file)).toContain("set -- codex --no-daemon -m gpt-5.5");
  expect(commandOf(file)).toContain("--dangerously-bypass-approvals-and-sandbox");
  expect(commandOf(file)).not.toMatch(/set -- claude/);
  expect(t.words).toBe("You are the Guide.");
});

test("no choice: the template's own command, as before", async () => {
  const { hub, made } = machine(["claude"]);
  await execTemplate(hub, "assistant", null, null);
  expect(commandOf(made()[0])).toMatch(/set -- claude; .*ouroboros-mcp --wrap .*exec "\$@"$/);
});

test("the chosen agent missing there: the template's own; neither there: a plain refusal, never a dead start", async () => {
  const a = machine(["claude"]);
  await execTemplate(a.hub, "assistant", null, { agent: "codex", model: null, effort: null, fast: false, perm: "auto" });
  expect(commandOf(a.made()[0])).toMatch(/set -- claude; .*ouroboros-mcp --wrap .*exec "\$@"$/);
  const b = machine([]);
  await expect(execTemplate(b.hub, "assistant", null, { agent: "codex", perm: "full" })).rejects.toThrow("Codex isn't installed on this computer");
  expect(b.made()).toEqual([]);
});

test("a space whose Guide has an archetype: its composed words are the first message, the command as before", async () => {
  const lead = JSON.stringify({ name: "lead", version: "abc12345", text: "You are the Guide.\n\nLEAD WORDS" });
  const { hub, made } = machine(["claude"], `[ "$*" = "archetypes guide --space sp1 --not-yggdrasil --json" ] || exit 9\nprintf '%s\\n' '${lead}'\n`);
  const t = await execTemplate(hub, "assistant", null, null, { space: "sp1", root: false });
  expect(t.words).toBe("You are the Guide.\n\nLEAD WORDS");
  const [file] = made();
  expect(file.slice(file.indexOf("\n---\n") + 5)).toBe("You are the Guide.\n\nLEAD WORDS\n");
  expect(commandOf(file)).toMatch(/set -- claude; /);
});

test("none named, a broken one, or a ouroboros-task without archetypes: the template's own words", async () => {
  for (const task of [`echo '{"name":null}'\n`, "echo 'ouroboros-task: No archetype' >&2; exit 1\n", "exit 2\n", undefined]) {
    const { hub, made } = machine(["claude"], task);
    const t = await execTemplate(hub, "assistant", null, null, { space: "sp1", root: false });
    expect(t.words).toBe("You are the Guide.");
    expect(made()[0]).toEndWith("---\nYou are the Guide.\n");
  }
});

test("Yggdrasil's start says it is Yggdrasil's: the service knows its root, the machine needn't work it out", async () => {
  const ygg = JSON.stringify({ name: "yggdrasil", text: "You are the Guide.\n\nROOT WORDS" });
  const { hub } = machine(["claude"], `[ "$*" = "archetypes guide --space home --yggdrasil --json" ] || exit 9\nprintf '%s\\n' '${ygg}'\n`);
  expect((await execTemplate(hub, "assistant", null, null, { space: "home", root: true })).words).toBe("You are the Guide.\n\nROOT WORDS");
});

// Every way a Guide starts carries the context hooks (core/clean-env.js HOOK_WRAP, service/restart.sh, ouro.command_line)
const HOOKED = /_ouro-wrap -- "\$@"/;

test("a Guide started from the template's own command, or from the chosen agent, carries the hooks", async () => {
  const own = machine(["claude"]);
  await execTemplate(own.hub, "assistant", null, null);
  expect(commandOf(own.made()[0])).toMatch(HOOKED);
  for (const agent of ["claude", "codex"]) {
    const { hub, made } = machine([agent]);
    await execTemplate(hub, "assistant", null, { agent, model: null, effort: null, fast: false, perm: "auto" });
    expect(commandOf(made()[0])).toMatch(new RegExp(`set -- ${agent}[^;]*; .*_ouro-wrap -- "\\$@"`));
  }
});

test("a template with no command: the chosen agent starts it, with the hooks and the Guide's archetype words", async () => {
  const lead = JSON.stringify({ name: "lead", text: "You are the Guide.\n\nLEAD WORDS" });
  for (const agent of ["claude", "codex"]) {
    const { hub, made } = machine([agent], `printf '%s\\n' '${lead}'\n`, null);
    const t = await execTemplate(hub, "assistant", null, { agent, model: null, effort: null, fast: false, perm: "auto" }, { space: "sp1", root: false });
    expect(t.name).not.toBe("assistant");
    const [file] = made();
    expect(commandOf(file)).toMatch(new RegExp(`set -- ${agent}[^;]*; .*_ouro-wrap -- "\\$@"`));
    expect(file.slice(file.indexOf("\n---\n") + 5)).toBe("You are the Guide.\n\nLEAD WORDS\n");
  }
});

test("a template with no command and no agent chosen: refused in plain words (herdr-core won't start one), nothing left behind", async () => {
  const lead = JSON.stringify({ name: "lead", text: "LEAD WORDS" });
  for (const task of [`printf '%s\\n' '${lead}'\n`, undefined]) {
    const { hub, made } = machine([], task, null);
    await expect(execTemplate(hub, "assistant", null, null, { space: "sp1", root: false })).rejects.toThrow(/has no command: line.*Settings › Agents/);
    expect(made()).toEqual([]);
  }
});

test("a template with no command and the chosen agent not installed: the install refusal, never a crash", async () => {
  const { hub, made } = machine([], undefined, null);
  await expect(execTemplate(hub, "assistant", null, { agent: "codex", perm: "full" })).rejects.toThrow("Codex isn't installed on this computer");
  expect(made()).toEqual([]);
});
