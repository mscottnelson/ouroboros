import { afterAll, expect, test } from 'bun:test'
import { putDraft, readDrafts, unsent } from './drafts.ts'

// a stand-in for the browser's storage, taken away after (other files' tests read it when it is there)
const was = (globalThis as { localStorage?: unknown }).localStorage
afterAll(() => {
  if (was === undefined) delete (globalThis as { localStorage?: unknown }).localStorage
  else (globalThis as { localStorage?: unknown }).localStorage = was
})
const kept = new Map<string, string>()
;(globalThis as { localStorage?: unknown }).localStorage = {
  getItem: (k: string) => kept.get(k) ?? null,
  setItem: (k: string, v: string) => void kept.set(k, v),
  removeItem: (k: string) => void kept.delete(k),
}
const load = () => import(`./kernel.ts?drafts=${Date.now()}-${Math.random()}`)

test("an older page's drafts (bare text by chat) read back under the same key", async () => {
  kept.set('ouroboros.drafts', JSON.stringify({ shop: 'half a thought', 'SHOP-3/worker': 'hello' }))
  const k = await load()
  expect(k.getDraft('shop')).toBe('half a thought')
  expect(k.getDraft('SHOP-3/worker')).toBe('hello')
  k.setDraft('shop', 'half a thought, and more')
  // the words stay bare text under the same key, so a page on an older build still reads them; when and the rest beside
  expect(JSON.parse(kept.get('ouroboros.drafts')!)).toEqual({ shop: 'half a thought, and more', 'SHOP-3/worker': 'hello' })
  expect(JSON.parse(kept.get('ouroboros.drafts.more')!).shop.at).toBeGreaterThan(0)
})

test('files already up and the message replied to come back after a reload; one still going up does not', async () => {
  kept.clear()
  const a = await load()
  a.setDraft('shop', 'see these')
  a.setUI({ files: { shop: [{ name: 'a.png', path: '/up/a.png', id: 'x1' }, { name: 'b.png', id: 'x2' }] } })
  a.setUI({ reply: { shop: { id: 'm7', who: 'agent', text: 'Which one?' } } })
  const b = await load()
  expect(b.getDraft('shop')).toBe('see these')
  expect(b.getState().ui.files.shop).toEqual([{ name: 'a.png', path: '/up/a.png' }])
  expect(b.getState().ui.reply.shop).toEqual({ id: 'm7', who: 'agent', text: 'Which one?' })
  // sending empties the box: nothing of it is kept
  b.setDraft('shop', '')
  b.setUI({ files: { shop: [] }, reply: {} })
  expect(JSON.parse(kept.get('ouroboros.drafts')!)).toEqual({})
  expect(JSON.parse(kept.get('ouroboros.drafts.more')!)).toEqual({})
})

test('a field other than a message box is kept by where it was typed, and is no chat draft', async () => {
  kept.clear()
  const k = await load()
  k.setDraft('art:a1#note', 'make the title bigger')
  expect((await load()).getDraft('art:a1#note')).toBe('make the title bigger')
  expect(unsent(readDrafts(JSON.parse(kept.get('ouroboros.drafts')!), JSON.parse(kept.get('ouroboros.drafts.more')!)))).toEqual([])
})

test('the unsent list: message boxes with words, files or pastes, newest first', () => {
  let all = readDrafts({ old: 'from before', blank: '   ' }, { gone: { at: 9 } })
  expect(Object.keys(all)).toEqual(['old', 'blank'])
  all = putDraft(all, 'shop', { t: 'newer' }, 200)
  all = putDraft(all, 'docs', { t: '', files: [{ name: 'a', path: '/a' }] }, 100)
  all = putDraft(all, 'art:a#note', { t: 'not a box' }, 300)
  expect(unsent(all).map((d) => d.key)).toEqual(['shop', 'docs', 'old'])
  expect(unsent({ p: { t: '', at: 5, reply: { id: 'm', text: 'x' } } }, (k) => (k === 'p' ? 1 : 0)).map((d) => d.key)).toEqual(['p'])
})
