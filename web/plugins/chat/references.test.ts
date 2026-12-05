import { expect, test } from 'bun:test'
import { Marked } from 'marked'
import type { Snapshot, Task } from '@shared/types.ts'
// its own copy: other tests replace markdown.tsx's module
const { linked, fileIn } = (await import('./markdown.tsx' + '?refs')) as typeof import('./markdown.tsx')

// OURO-91: every reference a Guide gives is a URI, and the chat shows every URI as a link. DOMPurify keeps only web
// links' hrefs, so the app's own forms become the #kind= links the renderer opens (toHtml).

const snap = {
  host: 'vm-a',
  places: [{ id: 'sp1', name: 'shop', machine: 'vm-a', chat: 'p:sp1', folder: '/home/u/dev/shop' }],
  machines: [],
  tasks: [{ id: 'SHOP-1', name: 'Fix login', place: 'sp1', status: 'work', on: 'vm-a' } as Task],
} as unknown as Snapshot
const md = (t: string) => linked(t, snap, [], 'sp1')

test('a task or space link in any words, an autolink or a bare URI is a link', () => {
  expect(md('see [the login fix](task:SHOP-1)')).toBe('see [Fix login](#task=SHOP-1)')
  expect(md('see <task:SHOP-1>.')).toBe('see [Fix login](#task=SHOP-1).')
  expect(md('see task:SHOP-1, then')).toBe('see [Fix login](#task=SHOP-1), then')
  expect(md('in [shop](space:sp1)')).toBe('in [shop](#space=sp1)')
  expect(md('in space:sp1.')).toBe('in [#shop](#space=sp1).')
  // the picked forms keep theirs
  expect(md('[#shop](space:sp1) and [@Fix login](task:SHOP-1)')).toBe('[#shop](#space=sp1) and [Fix login](#task=SHOP-1)')
})

test('a file URI is a link, in words or bare; code is left alone', () => {
  expect(md('[markup.js](file:///home/u/dev/shop/core/markup.js)')).toBe('[markup.js](#file=%2Fhome%2Fu%2Fdev%2Fshop%2Fcore%2Fmarkup.js)')
  expect(md('open file:///home/u/dev/shop/a.md.')).toBe('open [/home/u/dev/shop/a.md](#file=%2Fhome%2Fu%2Fdev%2Fshop%2Fa.md).')
  expect(md('`task:SHOP-1` and `file:///x`')).toBe('`task:SHOP-1` and `file:///x`')
})

test('web links stay markdown links: marked links them, bare ones too', () => {
  const out = new Marked({ gfm: true }).parse(md('PR https://github.com/o/r/pull/12 and [CI](https://github.com/o/r/actions/runs/9)'), { async: false }) as string
  expect(out).toContain('<a href="https://github.com/o/r/pull/12">')
  expect(out).toContain('<a href="https://github.com/o/r/actions/runs/9">CI</a>')
})

test("a file opens in the Files pane only inside the space's folder", () => {
  expect(fileIn(snap, 'sp1', '/home/u/dev/shop/core/markup.js')).toBe('core/markup.js')
  expect(fileIn(snap, 'sp1', '/home/u/dev/shopping/x')).toBeNull()
  expect(fileIn(snap, 'sp1', '/home/u/dev/shop/../secret')).toBeNull()
  expect(fileIn(snap, 'nope', '/home/u/dev/shop/x')).toBeNull()
})

test('no link nests in another, and an apostrophe ends a URI', () => {
  expect(md('[see task:SHOP-1 now](https://x.example)')).toBe('[see task:SHOP-1 now](https://x.example)')
  expect(md("task:SHOP-1's fix")).toBe("[Fix login](#task=SHOP-1)'s fix")
  const t0 = performance.now()
  md('x task:a' + '.'.repeat(40000) + 'x')
  expect(performance.now() - t0).toBeLessThan(200)
})

test('GitHub short references link through the settings file', () => {
  const withLinks = { ...snap, config: { links: { owner: 'acme', autolinks: [{ key_prefix: 'TICK-', url_template: 'https://tracker.example.com/TICK-<num>' }] } } } as unknown as Snapshot
  expect(linked('shop#12, TICK-4 and SHOP-1', withLinks, [], 'sp1')).toBe('[shop#12](https://github.com/acme/shop/issues/12), [TICK-4](https://tracker.example.com/TICK-4) and [Fix login](#task=SHOP-1)')
})
