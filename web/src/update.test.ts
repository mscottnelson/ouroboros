import { describe, expect, test } from 'bun:test'
import { afterLoad, IDLE_AFTER, mayRetry, RETRY_AFTER, safeNow, unkept, type Now } from './update.ts'

const calm: Now = { holds: 0, looking: 0, call: false, modal: false, unkept: false, hidden: false, idleMs: IDLE_AFTER }

describe('a newer web app (SHEP-337)', () => {
  test('reloads by itself when nothing would be lost and the page is hidden or idle', () => {
    expect(safeNow(calm)).toBe(true)
    expect(safeNow({ ...calm, idleMs: 0, hidden: true })).toBe(true)
  })
  test('waits (the chip shows) while in use, typing, dictating, uploading, in a call or with a sheet open', () => {
    expect(safeNow({ ...calm, idleMs: 5000 })).toBe(false)
    expect(safeNow({ ...calm, unkept: true, hidden: true })).toBe(false)
    expect(safeNow({ ...calm, holds: 1, hidden: true })).toBe(false)
    expect(safeNow({ ...calm, call: true, hidden: true })).toBe(false)
    expect(safeNow({ ...calm, modal: true, hidden: true })).toBe(false)
  })
  test('reading back in a chat holds it only while the page is on screen (it opens at the newest when you come back)', () => {
    expect(safeNow({ ...calm, looking: 1 })).toBe(false)
    expect(safeNow({ ...calm, looking: 1, hidden: true })).toBe(true)
  })
  test('a draft kept on the device no longer holds it; words in a field nothing keeps (a password, a form) do', () => {
    const f = (value: string, o: Partial<{ type: string; kept: boolean }> = {}) => ({ value, type: o.type ?? 'textarea', kept: o.kept ?? false })
    expect(unkept([f('half a message', { kept: true })])).toBe(false)
    expect(unkept([f('half a message')])).toBe(true)
    expect(unkept([f('hunter2', { type: 'password', kept: true })])).toBe(true)
    expect(unkept([f('  '), f('', { type: 'text' }), f('on', { type: 'checkbox' }), f('x', { type: 'file' })])).toBe(false)
  })
  test('says "Updated to …" once after a reload that brought the new build', () => {
    const mark = { from: 'assets/old.js', to: 'assets/new.js', at: 1000 }
    expect(afterLoad(mark, 'assets/new.js', '3.2.3', 2000)).toEqual({ said: 'Updated to 3.2.3', keep: null })
    // the mark is gone, so the next load says nothing
    expect(afterLoad(null, 'assets/new.js', '3.2.3', 3000)).toEqual({ said: null, keep: null })
  })
  test('a reload that brought the same old page back is not tried again by itself for a while', () => {
    const mark = { from: 'assets/old.js', to: 'assets/new.js', at: 1000 }
    const r = afterLoad(mark, 'assets/old.js', '3.2.2', 2000)
    expect(r).toEqual({ said: null, keep: mark })
    expect(mayRetry(r.keep, 'assets/old.js', 2000)).toBe(false)
    expect(mayRetry(r.keep, 'assets/old.js', 1000 + RETRY_AFTER)).toBe(true)
    expect(afterLoad(mark, 'assets/old.js', '3.2.2', 1000 + RETRY_AFTER).keep).toBeNull()
    expect(mayRetry(null, 'assets/old.js', 2000)).toBe(true)
  })
})

test('a release is a new build even when the screen code is the same (SHEP-337)', async () => {
  const { buildId } = await import('@shared/build.ts')
  const page = (v: string) => `<meta name="ouroboros-version" content="${v}"><script src="./assets/index-a.js"></script>`
  expect(buildId(page('3.2.2'))).not.toBe(buildId(page('3.2.3')))
  expect(buildId(page('3.2.2'))).toBe('assets/index-a.js v3.2.2')
})

test("main landing is said once per commit, soon after: what it brought, or why it didn't go in", async () => {
  const { landWords, LAND_SAY_FOR } = await import('./update.ts')
  const u = { state: 'ok' as const, from: 'a1', to: 'b2', n: 3, subject: 'Drafts kept', at: 1000 }
  expect(landWords(u, null, 2000)).toEqual({ text: 'Updated: 3 changes from main', tone: 'ok' })
  expect(landWords({ ...u, n: 1 }, null, 2000)?.text).toBe('Updated: 1 change from main')
  expect(landWords({ ...u, n: 0 }, null, 2000)?.text).toBe('Updated from main')
  // said here already, or long ago, or still on its way: nothing
  expect(landWords(u, 'b2', 2000)).toBeNull()
  expect(landWords(u, null, 1000 + LAND_SAY_FOR + 1)).toBeNull()
  expect(landWords({ ...u, state: 'checking' }, null, 2000)).toBeNull()
  expect(landWords({ ...u, state: 'failed', error: 'checks failed (tsc failed): nothing was installed' }, null, 2000))
    .toEqual({ text: "Main's newest didn't go in: checks failed (tsc failed): nothing was installed", tone: 'error' })
})
