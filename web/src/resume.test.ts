import { afterAll, expect, test } from 'bun:test'
import { RESUME_AFTER, resumeOf } from './update.ts'

// a stand-in for the tab's own storage, taken away after
const was = (globalThis as { sessionStorage?: unknown }).sessionStorage
afterAll(() => {
  if (was === undefined) delete (globalThis as { sessionStorage?: unknown }).sessionStorage
  else (globalThis as { sessionStorage?: unknown }).sessionStorage = was
})
const tab = new Map<string, string>()
;(globalThis as { sessionStorage?: unknown }).sessionStorage = {
  getItem: (k: string) => tab.get(k) ?? null,
  setItem: (k: string, v: string) => void tab.set(k, v),
  removeItem: (k: string) => void tab.delete(k),
}

test('what a reload would close comes back in the same tab: folds, the Tasks tab, an agent terminal, the Changes pane', async () => {
  const ui = { open: { Waiting: false }, tab: 'Scheduled', doneShown: 60, aterm: { shop: true }, artq: 'chart', diff: { src: 'task:SHOP-2', file: 'a.ts' } }
  tab.set('ouroboros.resume', JSON.stringify({ at: Date.now(), ui }))
  const { getState } = await import(`./kernel.ts?resume=${Date.now()}`)
  expect(getState().ui).toMatchObject(ui)
  // taken once: a later visit in this tab starts fresh
  expect(tab.has('ouroboros.resume')).toBe(false)
})

test('only those keys, and only right after: an old or odd one is ignored', () => {
  const now = 10_000_000
  expect(resumeOf({ at: now - 1000, ui: { tab: 'Scheduled', at: 'elsewhere', call: true } }, now)).toEqual({ tab: 'Scheduled' })
  expect(resumeOf({ at: now - RESUME_AFTER - 1, ui: { tab: 'Scheduled' } }, now)).toEqual({})
  expect(resumeOf('nonsense', now)).toEqual({})
})
