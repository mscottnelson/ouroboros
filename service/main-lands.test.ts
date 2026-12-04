import { expect, test } from "bun:test";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { landStatus } from "./main-lands.ts";

test("how main's last landing went is read from the runner's file, again only when it changes", () => {
  const f = join(mkdtempSync(join(tmpdir(), "land-")), "status.json");
  const read = landStatus(f);
  expect(read()).toBeNull();
  writeFileSync(f, JSON.stringify({ state: "ok", from: "a1", to: "b2", n: 3, subject: "Drafts kept", at: 5 }));
  expect(read()).toEqual({ state: "ok", from: "a1", to: "b2", n: 3, subject: "Drafts kept", at: 5 });
  writeFileSync(f, "not json at all, and longer");
  expect(read()).toBeNull();
});
