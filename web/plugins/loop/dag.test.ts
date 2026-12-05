import { expect, test } from 'bun:test'
import { DENSE, dagOf, flat, FULL, layout, targetOf, type Graph } from './dag.ts'

// the knowledge graph's loop scope as `graph --scope loop` answers it: two machines, a stream, Okeanos's own space
export const FIXTURE: Graph = {
  at: 7,
  nodes: [
    { id: 'okeanos', kind: 'okeanos', scope: 'loop', state: 'working', machine: 'mini', address: 't1', space: 'home', name: 'Home' },
    { id: 'guide:t3', kind: 'guide', scope: 'loop', state: 'idle', machine: 'mini', address: 't3', space: 'sp1', name: 'shop' },
    { id: 'guide:vm/t4', kind: 'guide', scope: 'loop', state: 'blocked', machine: 'vm', address: 'vm/t4', space: 'vm/sp2', name: 'garden' },
    { id: 'guide:t9', kind: 'guide', scope: 'loop', state: 'gone', machine: 'mini', address: 't9', space: 'sp9', name: 'old' },
    { id: 'space:home', kind: 'space', scope: 'loop', name: 'Home', machine: 'mini' },
    { id: 'space:sp1', kind: 'space', scope: 'loop', name: 'shop', machine: 'mini' },
    { id: 'space:vm/sp2', kind: 'space', scope: 'loop', name: 'garden', machine: 'vm' },
    { id: 'stream:store', kind: 'stream', scope: 'loop', machine: 'mini' },
    { id: 'task:SHOP-1', kind: 'task', scope: 'loop', state: 'running', title: 'Checkout', machine: 'mini', space: 'sp1' },
    { id: 'task:SHOP-2', kind: 'task', scope: 'loop', state: 'queued', title: 'Receipts', machine: 'mini', space: 'sp1' },
    { id: 'task:SHOP-3', kind: 'task', scope: 'loop', state: 'ready', title: 'Search', machine: 'mini', space: 'sp1' },
    { id: 'task:SHOP-4', kind: 'task', scope: 'loop', state: 'done', title: 'Old', machine: 'mini', space: 'sp1' },
    { id: 'task:GARDEN-1', kind: 'task', scope: 'loop', state: 'running', title: 'Photos', machine: 'mini', space: 'sp1' },
    { id: 'agent:mini/t8', kind: 'agent', scope: 'loop', state: 'working', machine: 'mini', address: 't8' },
    { id: 'agent:mini/t10', kind: 'agent', scope: 'loop', state: 'gone', machine: 'mini', address: 't10' },
    { id: 'agent:mini/t11', kind: 'agent', scope: 'loop', state: 'blocked', machine: 'mini', address: 't11' },
    { id: 'agent:mini/t12', kind: 'agent', scope: 'loop', state: 'gone', machine: 'mini', address: 't12' },
    { id: 'agent:mini/t20', kind: 'subagent', scope: 'loop', state: 'working', machine: 'mini', address: 't20', name: 'shop-1-review' },
    { id: 'agent:mini/t21', kind: 'subagent', scope: 'loop', state: 'idle', machine: 'mini', address: 't21' },
    { id: 'agent:mini/t22', kind: 'subagent', scope: 'loop', state: 'gone', machine: 'mini', address: 't22' },
  ],
  edges: [
    { from: 'okeanos', type: 'in-space', to: 'space:home' },
    { from: 'okeanos', type: 'oversees', to: 'guide:t3' },
    { from: 'okeanos', type: 'oversees', to: 'guide:vm/t4' },
    { from: 'okeanos', type: 'oversees', to: 'guide:t9' },
    { from: 'guide:t3', type: 'in-space', to: 'space:sp1' },
    { from: 'guide:vm/t4', type: 'in-space', to: 'space:vm/sp2' },
    { from: 'space:sp1', type: 'in-stream', to: 'stream:store' },
    { from: 'guide:t3', type: 'oversees', to: 'task:SHOP-1' },
    { from: 'guide:t3', type: 'oversees', to: 'task:SHOP-2' },
    { from: 'guide:t3', type: 'oversees', to: 'task:SHOP-3' },
    { from: 'guide:t3', type: 'oversees', to: 'task:SHOP-4' },
    // a task in one space started by another space's Guide (its agent's parent): it hangs under that Guide
    { from: 'guide:vm/t4', type: 'oversees', to: 'task:GARDEN-1' },
    { from: 'task:SHOP-1', type: 'oversees', to: 'agent:mini/t8' },
    { from: 'task:SHOP-4', type: 'oversees', to: 'agent:mini/t10' },
    { from: 'task:GARDEN-1', type: 'oversees', to: 'agent:mini/t11' },
    { from: 'task:SHOP-3', type: 'oversees', to: 'agent:mini/t12' },
    { from: 'agent:mini/t8', type: 'oversees', to: 'agent:mini/t20' },
    { from: 'agent:mini/t20', type: 'oversees', to: 'agent:mini/t21' },
    { from: 'agent:mini/t8', type: 'oversees', to: 'agent:mini/t22' },
    { from: 'task:SHOP-2', type: 'after', to: 'task:SHOP-1' },
  ],
}

const shape = (n: ReturnType<typeof dagOf>): unknown => ({ [n.id]: n.kids.map(shape) })

test('the tree: Okeanos › stream › Guides › tasks › subagents, across spaces and machines', () => {
  const root = dagOf(FIXTURE)
  expect(shape(root)).toEqual({
    okeanos: [
      { 'stream:store': [{ 'guide:t3': [{ 'task:SHOP-1': [{ 'agent:mini/t20': [{ 'agent:mini/t21': [] }] }] }, { 'task:SHOP-2': [] }, { 'task:SHOP-3': [] }] }] },
      { 'guide:vm/t4': [{ 'task:GARDEN-1': [] }] },
    ],
  })
  expect([root.label, root.role]).toEqual(['Okeanos', 'Guide of Guides'])
})

test("a stream's own Guide (a dreamer) sits under its stream", () => {
  const g: Graph = { ...FIXTURE, nodes: [...FIXTURE.nodes, { id: 'guide:t5', kind: 'guide', scope: 'loop', state: 'idle', machine: 'mini', address: 't5', name: 'dreamer-gardener' }],
    edges: [...FIXTURE.edges, { from: 'guide:t5', type: 'in-stream', to: 'stream:store' }] }
  expect(dagOf(g).kids.find((k) => k.id === 'stream:store')!.kids.map((k) => k.id)).toContain('guide:t5')
})

test('every node says its state and machine', () => {
  const by = Object.fromEntries(flat(dagOf(FIXTURE)).map((n) => [n.id, n]))
  expect(Object.fromEntries(Object.entries(by).map(([k, n]) => [k, n.level]))).toEqual({
    okeanos: 'work', 'stream:store': 'ready', 'guide:t3': 'idle', 'guide:vm/t4': 'need',
    'task:SHOP-1': 'work', 'task:SHOP-2': 'queued', 'task:SHOP-3': 'ready', 'task:GARDEN-1': 'need',
    'agent:mini/t20': 'work', 'agent:mini/t21': 'idle',
  })
  expect([by['guide:vm/t4'].machine, by['guide:vm/t4'].label, by['task:SHOP-1'].label, by['task:SHOP-1'].role]).toEqual(['vm', 'garden', 'Checkout', 'SHOP-1'])
  expect(by['agent:mini/t20'].label).toBe('shop-1-review')
})

test('a task whose agent is gone has stopped; Okeanos is there even before the graph knows it', () => {
  const g: Graph = { at: 1, nodes: [{ id: 'task:A-1', kind: 'task', scope: 'loop', state: 'running', title: 'A' }, { id: 'agent:m/t1', kind: 'agent', scope: 'loop', state: 'gone' }], edges: [{ from: 'task:A-1', type: 'oversees', to: 'agent:m/t1' }] }
  const root = dagOf(g)
  expect([root.id, root.level, root.kids[0].id, root.kids[0].level]).toEqual(['okeanos', 'stopped', 'task:A-1', 'stopped'])
})

test('a click goes to a Guide\'s chat, a task, or a subagent\'s task', () => {
  const by = Object.fromEntries(flat(dagOf(FIXTURE)).map((n) => [n.id, n]))
  expect(targetOf(by.okeanos)).toEqual({ place: 'home' })
  expect(targetOf(by['guide:vm/t4'])).toEqual({ place: 'vm/sp2' })
  expect(targetOf(by['task:GARDEN-1'])).toEqual({ task: 'GARDEN-1' })
  expect(targetOf(by['agent:mini/t21'])).toEqual({ task: 'SHOP-1', chat: 't:t21' })
  expect(targetOf(by['stream:store'])).toBeNull()
})

const ROWS = { okeanos: 0, stream: 1, guide: 2, task: 3, subagent: 4 } as const

test('the layout: a row per level, top to bottom; siblings side by side; after edges between tasks', () => {
  for (const m of [FULL, DENSE]) {
    const l = layout(dagOf(FIXTURE), m)
    const at = Object.fromEntries(l.boxes.map((b) => [b.n.id, b]))
    // a nested subagent sits one row below the subagent that started it
    for (const b of l.boxes) expect(b.y).toBe((b.n.id === 'agent:mini/t21' ? 5 : ROWS[b.n.kind]) * m.row)
    expect(new Set(l.boxes.map((b) => `${b.x},${b.y}`)).size).toBe(l.boxes.length)
    expect(at['task:SHOP-1'].x).toBeLessThan(at['task:SHOP-2'].x)
    expect(l.links.filter((k) => k.after).map((k) => [k.from.n.id, k.to.n.id])).toEqual([['task:SHOP-2', 'task:SHOP-1']])
    expect(l.h).toBe(5 * m.row + m.h)
  }
})

test('a stream is a band over its whole subtree, and the next partition starts past it', () => {
  const l = layout(dagOf(FIXTURE), FULL)
  const at = Object.fromEntries(l.boxes.map((b) => [b.n.id, b]))
  expect(l.bands.map((b) => b.n.id)).toEqual(['stream:store'])
  const [band] = l.bands
  for (const id of ['stream:store', 'guide:t3', 'task:SHOP-1', 'task:SHOP-3', 'agent:mini/t21']) {
    expect(at[id].x).toBeGreaterThanOrEqual(band.x)
    expect(at[id].x + FULL.w).toBeLessThanOrEqual(band.x + band.w)
    expect(at[id].y + FULL.h).toBeLessThanOrEqual(band.y + band.h)
  }
  expect(at['guide:vm/t4'].x).toBeGreaterThanOrEqual(band.x + band.w)
  expect(band.y).toBeLessThan(at['stream:store'].y)
  expect(band.y).toBeGreaterThan(at.okeanos.y + FULL.h)
})

// one Guide with n workers, each with a subagent
const wide = (n: number): Graph => {
  const g: Graph = { at: 1, nodes: [{ id: 'okeanos', kind: 'okeanos', scope: 'loop', state: 'working' }, { id: 'guide:g', kind: 'guide', scope: 'loop', state: 'idle' }, { id: 'space:s', kind: 'space', scope: 'loop' }, { id: 'stream:x', kind: 'stream', scope: 'loop' }], edges: [{ from: 'guide:g', type: 'in-space', to: 'space:s' }, { from: 'space:s', type: 'in-stream', to: 'stream:x' }] }
  for (let i = 0; i < n; i++) {
    g.nodes.push({ id: `task:T-${i}`, kind: 'task', scope: 'loop', state: 'running' }, { id: `agent:m/a${i}`, kind: 'agent', scope: 'loop', state: 'working' }, { id: `agent:m/s${i}`, kind: 'subagent', scope: 'loop', state: 'working' })
    g.edges.push({ from: 'guide:g', type: 'oversees', to: `task:T-${i}` }, { from: `task:T-${i}`, type: 'oversees', to: `agent:m/a${i}` }, { from: `agent:m/a${i}`, type: 'oversees', to: `agent:m/s${i}` })
  }
  return g
}

test('height is five rows whether one worker or forty; forty only widen it', () => {
  for (const m of [FULL, DENSE]) {
    const one = layout(dagOf(wide(1)), m), forty = layout(dagOf(wide(40)), m)
    expect(one.h).toBe(4 * m.row + m.h)
    expect(forty.h).toBe(one.h)
    expect(forty.w).toBeGreaterThan(one.w)
    expect(forty.boxes.length).toBe(3 + 80)
  }
})

test('every node keeps a box, and those with a click target keep it', () => {
  const root = dagOf(FIXTURE)
  const l = layout(root, FULL)
  expect(l.boxes.map((b) => b.n.id).sort()).toEqual(flat(root).map((n) => n.id).sort())
  expect(l.boxes.filter((b) => targetOf(b.n)).map((b) => b.n.id).sort()).toEqual(['agent:mini/t20', 'agent:mini/t21', 'guide:t3', 'guide:vm/t4', 'okeanos', 'task:GARDEN-1', 'task:SHOP-1', 'task:SHOP-2', 'task:SHOP-3'])
})

test('a task the graph keeps only as gone (removed from its list) is left out, not piled under Okeanos', () => {
  const g: Graph = { at: 1, nodes: [{ id: 'task:T-1', kind: 'task', scope: 'loop', state: 'gone' }, { id: 'agent:m/t1', kind: 'agent', scope: 'loop', state: 'gone' }], edges: [{ from: 'task:T-1', type: 'oversees', to: 'agent:m/t1' }] }
  expect(flat(dagOf(g)).map((n) => n.id)).toEqual(['okeanos'])
})

test("an agent's context: on its task's node, its Guide's by place, Okeanos for everything; a gone agent's isn't shown", async () => {
  const { contextOf, compactedWords, contextLabel, pctOf } = await import('./dag.ts')
  const c = (used: number, more = {}) => ({ used, window: 200_000, compactions: 0, ...more })
  const g: Graph = {
    ...FIXTURE,
    nodes: FIXTURE.nodes.map((n) => n.id === 'agent:mini/t8' ? { ...n, context: c(62_000, { compactions: 2, compacted_at: new Date(2026, 11, 4, 10, 14).getTime(), compacted_how: 'auto' as const }) }
      : n.id === 'guide:t3' ? { ...n, context: c(150_000) } : n.id === 'okeanos' ? { ...n, context: c(20_000) }
      : n.id === 'agent:mini/t10' ? { ...n, context: c(1) } : n),
  }
  const t8 = contextOf(g, { task: 'SHOP-1' })!
  expect(pctOf(t8)).toBe(31)
  expect(contextOf(g, { place: 'sp1' })!.used).toBe(150_000)
  expect(contextOf(g, { place: 'nowhere', everything: true })!.used).toBe(20_000)
  expect(contextOf(g, { task: 'SHOP-4' })).toBeUndefined()
  const now = new Date(2026, 11, 4, 12).getTime()
  expect(compactedWords(t8, now)).toBe('compacted 2× · auto 10:14')
  expect(compactedWords(t8, now + 86_400_000 * 2)).toBe('compacted 2× · auto Fri 10:14')
  expect(compactedWords(c(5))).toBe('')
  expect(contextLabel(t8, now)).toBe('Context 31% full, 62k of 200k tokens, compacted 2×, last automatically at 10:14')
  expect(contextLabel(c(5_000))).toBe('Context 3% full, 5k of 200k tokens, never compacted')
  const { sizeWords } = await import('./dag.ts')
  // no window known (a Claude Code session under 200K): its tokens, no percent; just compacted: no size yet
  expect([pctOf({ used: 63_000, compactions: 0 }), sizeWords({ used: 63_000, compactions: 0 })]).toEqual([null, '63k'])
  expect(contextLabel({ compactions: 1, compacted_how: 'manual' })).toBe('Context size not reported since, compacted 1×, last by hand')
  expect(contextOf({ ...g, nodes: g.nodes.map((n) => n.id === 'agent:mini/t8' ? { ...n, context: { compactions: 0 } } : n) }, { task: 'SHOP-1' })).toBeUndefined()
  // the map's nodes carry it: a task its agent's, a Guide its own
  const all = flat(dagOf(g))
  expect(all.find((n) => n.id === 'task:SHOP-1')!.ctx!.used).toBe(62_000)
  expect(all.find((n) => n.id === 'guide:t3')!.ctx!.used).toBe(150_000)
})
