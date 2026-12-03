import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import * as N from "./newspace.js";
import * as MA from "./machine-add.js";

const root = join(import.meta.dir, "..");
const read = (p) => readFileSync(join(root, p), "utf8");

test("New space's words are the window's", () => {
  expect([N.WORDS.title, N.WORDS.label, N.WORDS.placeholder, N.WORDS.browse, N.WORDS.create, N.WORDS.creating]).toEqual(
    ["New space", "Icon and folder", "~/path/to/folder", "Browse…", "Create space", "Creating…"]);
  expect(N.WORDS.missing).toBe("This folder doesn't exist. It will be created.");
  expect([N.WORDS.makeRepo, N.WORDS.makeRepoWhy, N.WORDS.isRepo]).toEqual(
    ["Make it a git repo", "so each task gets its own worktree", "A git repo: each task gets its own worktree"]);
  expect(N.WORDS.cantList("~/x", "vm")).toBe("Couldn't list ~/x on vm.");
  expect(N.WORDS.cantRepo("")).toBe("Couldn't make it a git repo: git failed");
});

test("the field, its suggestions and where it starts", () => {
  const home = "/h/me";
  expect(N.pathOf("~/dev/x/", home)).toBe("/h/me/dev/x");
  expect(N.pathOf("~", home)).toBe(home);
  expect(N.pathOf("shep", home)).toBe(null);
  expect(N.tilde("/h/me/dev", home)).toBe("~/dev");
  expect(N.base(home, home)).toBe("Home");
  const recent = ["/h/me/dev/a", "/h/me/dev/b", "/srv/c", "/h/me/x", "/h/me/y", "/h/me/z"];
  expect(N.suggestions(recent, "", home)).toHaveLength(N.SHOWN);
  expect(N.suggestions(recent, "~/dev/a", home)).not.toContain("/h/me/dev/a");
  expect(N.suggestions(recent, "c", home)).toEqual(["/srv/c"]);
  expect(N.startFolder("/h/me/dev/a/src", recent, home)).toBe("/h/me/dev/a");
  expect(N.startFolder("/tmp/scratch", recent, home)).toBe(home);
  expect(N.startFolder(null, recent, home)).toBe(home);
  expect(N.offersRepo("/h/me/new", false, home)).toBe(true);
  expect(N.offersRepo(home, false, home)).toBe(false);
  expect(N.offersRepo("/h/me/r", true, home)).toBe(false);
  expect(N.placeName(home, "", home)).toBe("Home");
  expect(N.placeName("/h/me/r/sub", "/h/me/r", home)).toBe("r");
  expect(N.recentFrom("/a\n/a\n/h/.ouroboros/worktrees/r/b\n/b\n")).toEqual(["/a", "/b"]);
  expect(N.recentCandidates([{ cwd: "/a", at: 1 }, { cwd: "/b", at: 3 }, { cwd: "/a", at: 5 }, { cwd: "/w/.ouroboros/worktrees/x", at: 9 }])).toEqual(["/a", "/b"]);
});

test("the field's list follows the typed path, as a shell completes one", () => {
  const home = "/h/me";
  expect(N.typedDir("~/dev/", home)).toEqual({ dir: "/h/me/dev", word: "" });
  expect(N.typedDir("~/dev/sh", home)).toEqual({ dir: "/h/me/dev", word: "sh" });
  expect(N.typedDir("~/dev/ouroboros/", home)).toEqual({ dir: "/h/me/dev/ouroboros", word: "" });
  expect(N.typedDir("~/", home)).toEqual({ dir: home, word: "" });
  expect(N.typedDir("~/de", home)).toEqual({ dir: home, word: "de" });
  expect(N.typedDir("/", home)).toEqual({ dir: "/", word: "" });
  expect(N.typedDir("/us", home)).toEqual({ dir: "/", word: "us" });
  expect(N.typedDir("/srv//x", home)).toEqual({ dir: "/srv", word: "x" });
  for (const t of ["", "~", "shep", "dev/sh"]) expect(N.typedDir(t, home)).toBe(null);
  expect(N.asDir(home, home)).toBe("~/");
  expect(N.asDir("/h/me/dev", home)).toBe("~/dev/");
  expect(N.asDir("/", home)).toBe("/");
  expect(N.asDir("/srv", home)).toBe("/srv/");
  const kids = ["/h/me/dev/Ashes", "/h/me/dev/notes", "/h/me/dev/Shelter", "/h/me/dev/shell", "/h/me/dev/x"];
  expect(N.matching(kids, "")).toEqual(kids);
  expect(N.matching(kids, "sh")).toEqual(["/h/me/dev/Shelter", "/h/me/dev/shell", "/h/me/dev/Ashes"]);
  expect(N.matching(kids, "SHE")).toEqual(["/h/me/dev/Shelter", "/h/me/dev/shell", "/h/me/dev/Ashes"]);
  expect(N.matching(kids, "zz")).toEqual([]);
});

test("the service's New space reads this core", () => {
  expect(read("service/spaces.ts")).toContain('from "../core/newspace.js"');
});

test("Add machine: the ssh config's hosts, when it needs a terminal, its words", () => {
  const hosts = MA.parseConfig("Host *\n  User x\nHost vps box\n  HostName 10.0.0.7\n  User me\nHost mini\nMatch host y\n  User z\n");
  expect(hosts).toEqual([{ alias: "vps", aliases: ["box"], hostname: "10.0.0.7", user: "me" }, { alias: "mini", aliases: [], hostname: null, user: null }]);
  expect(MA.hostSub(hosts[0])).toBe("me@10.0.0.7");
  expect(MA.hostSub({ alias: "a", aliases: ["b", "c"], hostname: null, user: null })).toBe("also b, c");
  expect(MA.needsTerminal({ kind: "host_key" })).toBe(true);
  expect(MA.needsTerminal({ message: "Permission denied (publickey)" })).toBe(true);
  expect(MA.needsTerminal({ message: "No route to host" })).toBe(false);
  expect(MA.failure({ code: 0 })).toBe(null);
  expect(MA.failure({ code: 1, stdout: '{"error":{"kind":"auth_failed","message":"no"}}', stderr: "" })).toEqual({ kind: "auth_failed", message: "no" });
  expect(MA.isAdded([{ target: "me@vps", name: "vps" }], "vps")).toBe(true);
  expect(MA.terminalName("Me@Box.local")).toBe("add-me-box-local");
  expect([MA.WORDS.title, MA.WORDS.fromConfig, MA.WORDS.noHosts, MA.WORDS.orType, MA.WORDS.placeholder]).toEqual(
    ["Add machine", "From your ssh config", "Your ssh config lists no hosts", "Or type how ssh reaches it", "user@host"]);
  expect(read("service/actions.ts")).toContain('from "../core/machine-add.js"');
});

test("Add machine links Ouroboros's own session on both ends, never herdr-core's default", () => {
  expect(MA.command("<host>", "ouroboros")).toBe("HC_SESSION=ouroboros hc machine add <host> --session ouroboros");
  expect(MA.command("me@vps", "")).toBe("hc machine add me@vps");
  expect(MA.addArgs("me@vps", "ouroboros")).toEqual(["machine", "add", "me@vps", "--session", "ouroboros", "--json"]);
  expect(MA.addArgs("me@vps", "default")).toEqual(["machine", "add", "me@vps", "--json"]);
  expect(read("service/actions.ts")).toContain("hc(MA.addArgs(target, SESSION))");
  expect(read("service/main.ts")).toContain("addMachine: MA.command(");
});

test("a link to the far machine's default core is caught, with the commands that link it again", () => {
  const m = { name: "mini", target: "me@mini", session: null };
  expect(MA.otherSession(m, "ouroboros")).toBe(true);
  expect(MA.otherSession({ ...m, session: "ouroboros" }, "ouroboros")).toBe(false);
  expect(MA.otherSession(m, "")).toBe(false);
  expect(MA.relink(m, "ouroboros")).toBe(
    "`HC_SESSION=ouroboros hc machine rm mini`, then `HC_SESSION=ouroboros hc machine add me@mini --session ouroboros --name mini`");
  expect(MA.relink({ name: "box", target: "fly ssh console -C", via: true, session: null }, "ouroboros")).toBe(
    "`HC_SESSION=ouroboros hc machine rm box`, then `HC_SESSION=ouroboros hc machine add --via 'fly ssh console -C' --session ouroboros --name box`");
  // serve-from asks before it installs anything: a link to another core never shows Ouroboros's service there
  const sf = read("service/serve-from.ts");
  expect(sf).toContain("MA.otherSession(");
  expect(sf.indexOf("MA.otherSession(")).toBeLessThan(sf.indexOf("const BUILD = buildId()"));
});

test("the Machine choice: only reachable machines, shown for two or more, preselected as asked", () => {
  const keys = N.reachable([{ key: null, on: true }, { key: "vm", on: false }, { key: "mini", on: true }]);
  expect(keys).toEqual([null, "mini"]);
  expect(N.choosesMachine(keys)).toBe(true);
  expect(N.choosesMachine([null])).toBe(false);
  expect(N.WORDS.machine).toBe("Machine");
  // a machine's + wins, then the shown space's, then the first reachable
  expect(N.startMachine(keys, "mini", null)).toBe("mini");
  expect(N.startMachine(keys, undefined, "mini")).toBe("mini");
  expect(N.startMachine(keys, "vm", "mini")).toBe("mini");
  expect(N.startMachine(keys, "vm", "vm")).toBe(null);
  expect(N.startMachine([], null, null)).toBe(undefined);
});

test("where new spaces and a home space's terminals start: the set folder, else ~/Code, and home space's field there too", () => {
  const home = "/h/me", code = "/h/me/Code";
  expect(N.START_DEFAULT).toBe("~/Code");
  expect(N.startCandidates("")).toEqual(["~/Code", "~/dev"]);
  expect(N.startCandidates(null)).toEqual(["~/Code", "~/dev"]);
  expect(N.startCandidates(" ~/work ")).toEqual(["~/work", "~/Code", "~/dev"]);
  expect(N.startFolder(home + "/", [], home, code)).toBe(code);
  // a home space shown (Yggdrasil, Home) or none: the start folder, never ~ itself
  expect(N.startFolder(home, [], home, code)).toBe(code);
  expect(N.startFolder(null, [], home, code)).toBe(code);
  expect(N.startFolder("/tmp/x", [], home, code)).toBe(code);
  // another space shown: its folder, as before
  expect(N.startFolder("/h/me/dev/a/src", ["/h/me/dev/a"], home, code)).toBe("/h/me/dev/a");
});
