import { expect, test } from 'bun:test'
import fix from '../../test/fixtures/scope-graph.json'
import type { Place, Snapshot, Task } from './types.ts'
import { elsewhere, fromGraph, knownScope, toGraph, OKEANOS, scopeTasks, selectionScope, subtree, trail, widenTo } from './scope.ts'

test('subtree answers as the graph contract does (test_graph.py reads the same fixture)', () => {
  for (const [id, want] of Object.entries(fix.subtree)) expect([...subtree(fix, id)].sort()).toEqual(want)
})

const place = (id: string, name: string, x: Partial<Place> = {}): Place => ({ id, name, machine: 'm', level: 0, status: 'idle', chat: id, ...x }) as Place
const task = (id: string, pl: string, status: Task['status']): Task => ({ id, name: id, place: pl, status, state: status, on: 'm', created: '', age: '' }) as Task
const snap = {
  host: 'm',
  everything: 'home',
  places: [place('home', 'home', { home: true }), place('shop', 'shop'), place('blog', 'blog'), place('notes', 'notes'), place('vshop', 'shop', { machine: 'vm' })],
  machines: [],
  sections: [{ id: 's:store', name: 'Store', spaces: ['shop'] }, { id: 's:writing', name: 'Writing', parent: 's:store', spaces: ['blog'] }],
  tasks: [task('SHOP-1', 'shop', 'work'), task('SHOP-2', 'shop', 'need'), task('SHOP-3', 'shop', 'todo'), task('BLOG-1', 'blog', 'ready'),
    task('NOTES-1', 'notes', 'need'), task('EV-1', 'home', 'work'), task('vm:SHOP-9', 'vshop', 'need')],
  needs: [],
} as unknown as Snapshot
const ids = (s: Set<string> | null) => (s ? [...s].sort() : 'all')

test('each node kind scopes to its subtree: Okeanos all, a stream its spaces, a Guide its own, a task itself and its side tasks', () => {
  expect(ids(scopeTasks(snap, fix, OKEANOS))).toBe('all')
  expect(ids(scopeTasks(snap, fix, 'stream:s:store'))).toEqual(['BLOG-1', 'SHOP-1', 'SHOP-2', 'SHOP-3'])
  expect(ids(scopeTasks(snap, fix, 'stream:s:writing'))).toEqual(['BLOG-1'])
  expect(ids(scopeTasks(snap, fix, 'space:shop'))).toEqual(['SHOP-1', 'SHOP-2', 'SHOP-3'])
  expect(ids(scopeTasks(snap, fix, 'task:SHOP-1'))).toEqual(['SHOP-1', 'SHOP-3'])
  expect(ids(scopeTasks(snap, fix, 'task:SHOP-2'))).toEqual(['SHOP-2'])
})

test('with no graph the snapshot alone still scopes; a remote task (not in this graph) is in its space', () => {
  expect(ids(scopeTasks(snap, null, 'space:shop'))).toEqual(['SHOP-1', 'SHOP-2', 'SHOP-3'])
  expect(ids(scopeTasks(snap, null, 'task:SHOP-1'))).toEqual(['SHOP-1'])
  expect(ids(scopeTasks(snap, fix, 'space:vshop'))).toEqual(['vm:SHOP-9'])
})

test('a stream\'s graph subtree counts too: a task its Guides oversee in a space outside the stream', () => {
  const g = { nodes: fix.nodes, edges: [...fix.edges, { from: 'guide:t4', type: 'oversees', to: 'task:NOTES-1' }] }
  expect(scopeTasks(snap, g, 'stream:s:store')!.has('NOTES-1')).toBe(true)
  expect(toGraph('stream:s:store')).toBe('stream:store')
  expect(fromGraph('stream:store')).toBe('stream:s:store')
  expect(toGraph('space:shop')).toBe('space:shop')
})

test('a task its Guide oversees from another space is in that Guide\'s scope', () => {
  const g = { nodes: [...fix.nodes, { id: 'task:NOTES-1', kind: 'task' }], edges: [...fix.edges, { from: 'guide:t3', type: 'oversees', to: 'task:NOTES-1' }] }
  expect(scopeTasks(snap, g, 'space:shop')!.has('NOTES-1')).toBe(true)
})

test('the selection names the scope: an open task, else the space, Everything is Okeanos', () => {
  expect(selectionScope(snap, 'home', null)).toBe(OKEANOS)
  expect(selectionScope(snap, 'shop', null)).toBe('space:shop')
  expect(selectionScope(snap, 'shop', 'SHOP-1')).toBe('task:SHOP-1')
  expect(selectionScope(snap, 'gone', null)).toBe(OKEANOS)
})

test('the breadcrumb: Okeanos › streams › Guide › task', () => {
  expect(trail(snap, 'task:BLOG-1').map((c) => c.id)).toEqual([OKEANOS, 'stream:s:store', 'stream:s:writing', 'space:blog', 'task:BLOG-1'])
  expect(trail(snap, 'space:notes').map((c) => c.label)).toEqual(['Okeanos', '#notes'])
  expect(trail(snap, OKEANOS).length).toBe(1)
})

test('"+N elsewhere" counts what needs you outside the scope, and widens to the smallest scope holding them', () => {
  const blog = scopeTasks(snap, fix, 'space:blog')
  expect(elsewhere(snap, blog).map((t) => t.id).sort()).toEqual(['NOTES-1', 'SHOP-2', 'vm:SHOP-9'])
  expect(elsewhere(snap, null)).toEqual([])
  const shop2 = snap.tasks.filter((t) => t.id === 'SHOP-2')
  expect(widenTo(snap, fix, 'space:blog', shop2)).toBe('stream:s:store')
  expect(widenTo(snap, fix, 'space:blog', elsewhere(snap, blog))).toBe(OKEANOS)
})

test('a scope from a link counts only while it names something here', () => {
  expect(knownScope(snap, 'stream:s:store')).toBe('stream:s:store')
  expect(knownScope(snap, 'stream:nope')).toBe(null)
  expect(knownScope(snap, 'space:home')).toBe(null)
  expect(knownScope(snap, 'task:SHOP-1')).toBe('task:SHOP-1')
  expect(knownScope(snap, 'junk')).toBe(null)
})
