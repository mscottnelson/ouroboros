// A quiet moment for the service to start again on new code (main lands live, bin/ouroboros --gentle): no message,
// upload or other action on its way, and none for a little while (a page sends the next part of what it was doing).
export const QUIET_MS = 20_000;
let busy = 0;
let last = 0;

/** run an action the person's page is waiting on: the service doesn't restart under it */
export async function whileBusy<T>(run: () => Promise<T>): Promise<T> {
  busy++;
  try {
    return await run();
  } finally {
    busy--;
    last = Date.now();
  }
}

export const quietAt = (now: number) => busy === 0 && now - last >= QUIET_MS;
