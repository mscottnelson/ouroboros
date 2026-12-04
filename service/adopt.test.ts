import { expect, test } from "bun:test";
import { adoptAll, itemOf, sessions } from "./adopt.ts";

const row = (session: string, cwd: string, space: string | null = null) => ({ agent: "claude", session, title: "Fix login", cwd, space });

test("a row from the page is checked before anything runs", () => {
  expect(itemOf(row("11111111-aaaa", "/w/app", "sp-app"))).toEqual({ agent: "claude", session: "11111111-aaaa", title: "Fix login", cwd: "/w/app", space: "sp-app" });
  expect(itemOf({ ...row("11111111-aaaa", "/w/app"), agent: "bash" })).toBe(null);
  expect(itemOf(row("--help", "/w/app"))).toBe(null);
  expect(itemOf(row("11111111-aaaa", "w/app"))).toBe(null);
  expect(itemOf(row("11111111-aaaa", "/w/app", "../x"))?.space).toBe(null);
});

test("adopt runs ouroboros-task per session; a folder without a space gets one, once", async () => {
  const ran: string[][] = [], made: string[] = [];
  const run = async (cmd: string[]) => { ran.push(cmd); return cmd[2] === "bad-session-1" ? { code: 1, stdout: '{"error": "That session is a task already."}', stderr: "" } : { code: 0, stdout: "{}", stderr: "" }; };
  const items = [row("11111111-aaaa", "/w/app", "sp-app"), row("22222222-bbbb", "/w/new"), row("33333333-cccc", "/w/new"), row("bad-session-1", "/w/app", "sp-app")].map((x) => itemOf(x)!);
  const done = await adoptAll(items, run, async (cwd) => { made.push(cwd); return "sp-new"; });
  expect(made).toEqual(["/w/new"]);
  expect(ran[0]).toEqual(["ouroboros-task", "adopt", "11111111-aaaa", "--agent", "claude", "--title", "Fix login", "--space", "sp-app", "--folder", "/w/app", "--json"]);
  expect(ran[1].slice(7, 9)).toEqual(["--space", "sp-new"]);
  expect(done.map((d) => [d.ok, d.error ?? null])).toEqual([[true, null], [true, null], [true, null], [false, "That session is a task already."]]);
});

test("the list comes from ouroboros-task sessions, its refusal in words", async () => {
  expect(await sessions(async () => ({ code: 0, stdout: '{"sessions": [{"session": "s"}]}', stderr: "" }))).toEqual({ sessions: [{ session: "s" }] });
  expect((await sessions(async () => ({ code: 2, stdout: "", stderr: "boom\nno hc" }))).error).toBe("no hc");
});
