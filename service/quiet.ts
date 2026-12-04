// A quiet moment to stop the service for an update (main lands live: ouroboros_task/main_lands.py asks /api/health):
// no message, upload or other action on its way, and none for a little while (a page sends the next part of what it
// was doing). Agents run in herdr-core and go on; pages reconnect and send their outbox again by themselves.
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
