import { expect, test } from "bun:test";
import { QUIET_MS, quietAt, whileBusy } from "./quiet.ts";

test("a restart that waits for a quiet moment waits for a message or upload on its way, and a little after", async () => {
  const t0 = Date.now();
  expect(quietAt(t0 + QUIET_MS)).toBe(true);
  let done!: () => void;
  const sending = whileBusy(() => new Promise<string>((r) => (done = () => r("sent"))));
  expect(quietAt(Date.now() + 10 * QUIET_MS)).toBe(false);
  done();
  expect(await sending).toBe("sent");
  expect(quietAt(Date.now())).toBe(false);
  expect(quietAt(Date.now() + QUIET_MS)).toBe(true);
  // one that fails still counts as over
  await whileBusy(async () => { throw new Error("x"); }).catch(() => {});
  expect(quietAt(Date.now() + QUIET_MS)).toBe(true);
});
