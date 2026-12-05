import { expect, test } from 'bun:test'
import type { Snapshot } from '@shared/types.ts'
import { mentionItems } from './mentions.tsx'

// @mentions start in the scope (docs/ouroboros.md: Scope follows selection); nothing there matching shows the rest
const task = (id: string, place: string) => ({ id, name: `Task ${id}`, place, on: 'm', status: 'working', state: 'working' })
const snap = { host: 'm', places: [{ id: 'shop', name: 'shop', machine: 'm' }, { id: 'blog', name: 'blog', machine: 'm' }], tasks: [task('SHOP-1', 'shop'), task('BLOG-1', 'blog')] } as unknown as Snapshot
const got = { spaces: [{ id: 'shop', name: 'shop', route: '', machine: 'm', target: 'shop' }, { id: 'blog', name: 'blog', route: '', machine: 'm', target: 'blog' }] }
const refs = (ids: Set<string> | null, q = '') => mentionItems(snap, 'shop', '@', q, got as never, ids).map((i) => (i.kind === 'task' ? i.task.id : '')).sort()

test('@ lists the scope\'s tasks, every reachable one with no scope, and the rest when none in scope match', () => {
  expect(refs(new Set(['SHOP-1']))).toEqual(['SHOP-1'])
  expect(refs(null)).toEqual(['BLOG-1', 'SHOP-1'])
  expect(refs(new Set(['SHOP-1']), 'BLOG')).toEqual(['BLOG-1'])
})
