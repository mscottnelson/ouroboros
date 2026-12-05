import { afterAll, expect, test } from 'bun:test'
import type { Snapshot } from '@shared/types.ts'

// The URL carries the scope (docs/ouroboros.md, Scope follows selection): a reload, a phone or a shared link opens the
// same view; a new selection drops a scope picked for the last one.
;(globalThis as { location?: unknown }).location = new URL('http://app.test/')
const { getState, go, openLink, openTask, setUI, urlOf } = await import('./kernel.ts')
const { scopeOf, setScope } = await import('./scoped.ts')
const { streamNeeds } = await import('./list.tsx')

const place = (id: string) => ({ id, name: id, machine: 'm', level: 0, status: 'idle', chat: `p:${id}` })
const task = (id: string, pl: string, status = 'working') => ({ id, name: id, place: pl, on: 'm', status, state: status, agent: { chat: `${id}/worker` } })
const snap = {
  name: '', host: 'm', user: '', everything: 'home', settings: {}, machines: [], needs: [],
  places: [place('home'), place('shop'), place('blog')],
  sections: [{ id: 's:store', name: 'Store', spaces: ['shop'] }, { id: 's:writing', name: 'Writing', parent: 's:store', spaces: ['blog'] }],
  tasks: [task('SHOP-1', 'shop', 'need'), task('BLOG-1', 'blog', 'ready')],
} as unknown as Snapshot
Object.assign(getState(), { snap })
// one process runs every test file: leave no location or scope behind
afterAll(() => { setUI({ scope: null, task: null }); delete (globalThis as { location?: unknown }).location })

test('a link with a scope opens in it, and the scope goes back into the URL', () => {
  setUI({ scope: null, at: 'home', task: null })
  openLink('http://app.test/?place=shop&scope=stream%3As%3Astore')
  expect(getState().ui).toMatchObject({ at: 'shop', scope: 'stream:s:store' })
  expect(scopeOf(snap, getState().ui)).toBe('stream:s:store')
  const url = urlOf({ ...getState().ui })
  expect(url).toContain('scope=stream%3As%3Astore')
  setUI({ scope: null, at: 'home' })
  openLink(`http://app.test${url}`)
  expect(getState().ui).toMatchObject({ at: 'shop', scope: 'stream:s:store' })
})

test('a new selection drops the scope; the selection\'s own scope is never written', () => {
  setUI({ at: 'shop', task: null, scope: 'stream:s:store' })
  go('blog')
  expect(getState().ui.scope).toBe(null)
  expect(scopeOf(snap, getState().ui)).toBe('space:blog')
  setScope('space:blog')
  expect(getState().ui.scope).toBe(null)
  setScope('okeanos')
  expect(getState().ui.scope).toBe('okeanos')
  openTask('SHOP-1')
  expect(getState().ui.scope).toBe(null)
  expect(scopeOf(snap, getState().ui)).toBe('task:SHOP-1')
  // widening from a task closes it, back to the list
  setScope('stream:s:store')
  expect(getState().ui).toMatchObject({ task: null, scope: 'stream:s:store' })
})

test('a scope a link names that is gone here falls back to the selection\'s', () => {
  expect(scopeOf(snap, { at: 'shop', task: null, scope: 'stream:gone' })).toBe('space:shop')
})

test('a stream\'s sidebar count is its subtree\'s sum', () => {
  const groups = [{ id: 's:store', name: 'Store', depth: 0, spaces: [snap.places[1]] }, { id: 's:writing', name: 'Writing', depth: 1, parent: 's:store', spaces: [snap.places[2]] }]
  expect(streamNeeds(snap, groups as never, groups[0] as never)).toBe(2)
  expect(streamNeeds(snap, groups as never, groups[1] as never)).toBe(1)
})
