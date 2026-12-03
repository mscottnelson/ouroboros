import { expect, test } from 'bun:test'
import type { LiveAgent, Snapshot, Task } from '@shared/types.ts'
import { boardOf, fleetRows, unfolded } from './board.ts'

const task = (id: string, status: Task['status'], place: string, more: Partial<Task> = {}) => ({ id, name: `Task ${id}`, status, place, state: status, on: '', created: '', age: '', ...more }) as Task
const agent = (address: string, state: LiveAgent['state'], more: Partial<LiveAgent> = {}): LiveAgent => ({ address, machine: null, state, role: 'agent', ...more })

const snap = (more: Partial<Snapshot> = {}) => ({
  host: 'mini', everything: 'home',
  machines: [{ id: 'm:mini', machine: 'mini', name: 'Mac mini', status: 'idle' }, { id: 'm:vm', machine: 'vm', name: 'VM', status: 'idle' }],
  places: [
    { id: 'home', name: 'home', machine: 'mini', home: true, status: 'idle', chat: 'home', level: 0 },
    { id: 'a', name: 'alpha', machine: 'mini', status: 'idle', chat: 'a', level: 2 },
    { id: 'b', name: 'beta', machine: 'mini', status: 'idle', chat: 'b', level: 2, needs: true },
    { id: 'c', name: 'gamma', machine: 'vm', status: 'idle', chat: 'c', level: 2 },
    { id: 'old', name: 'old', machine: 'mini', status: 'idle', chat: 'old', level: 2, archived: true },
  ],
  sections: [{ id: 'pinned', name: 'Pinned', spaces: ['a'] }, { id: 's:one', name: 'One', emoji: '🧾', spaces: ['a', 'b', 'old'] }, { id: 's:two', name: 'Two', spaces: ['c'] }],
  tasks: [
    task('A-1', 'work', 'a'), task('A-2', 'queued', 'a', { after: ['A-1'], afterTitle: 'Task A-1' }), task('A-3', 'done', 'a'),
    task('B-1', 'need', 'b', { needsAt: 5, report: { msg: 'Which provider?' } as any }), task('B-2', 'ready', 'b', { needsAt: 1 }),
    task('C-1', 'work', 'c', { subagents: [{ chat: 't:vm/t9', title: 'Reviewer · Codex', status: 'needs', at: 0 }] }),
  ],
  needs: [{ id: 'q1', chat: 'b', place: 'b', at: 3, text: 'Merge the two lists?' }],
  agents: [
    agent('t1', 'idle', { role: 'guide', place: 'a' }), agent('t2', 'blocked', { role: 'guide', place: 'b' }),
    agent('t3', 'working', { role: 'worker', task: 'A-1', place: 'a', parent: 't1' }),
    agent('t4', 'blocked', { role: 'worker', task: 'B-1', place: 'b', parent: 't2' }),
    agent('vm/t8', 'working', { machine: 'vm', role: 'worker', task: 'C-1', place: 'c' }),
    agent('vm/t9', 'blocked', { machine: 'vm', role: 'helper', task: 'C-1', place: 'c', parent: 'vm/t8' }),
    agent('vm/t10', 'working', { machine: 'vm', role: 'helper', task: 'C-1', place: 'c', parent: 'vm/t9' }),
    agent('t5', 'stalled', { role: 'worker', task: 'A-1', place: 'a', parent: 't1' }),
    agent('t20', 'idle', { name: 'scratch' }),
  ],
  ...more,
}) as unknown as Snapshot

test('agents now: counted from the live agents, by state and machine', () => {
  expect(boardOf(snap()).counts).toEqual({ total: 9, working: 3, idle: 2, blocked: 3, stalled: 1, machines: [{ name: 'Mac mini', n: 6 }, { name: 'VM', n: 3 }] })
})

test('streams are the sidebar groups, Pinned left out; ungrouped spaces last; archived spaces and done tasks gone', () => {
  const b = boardOf(snap())
  expect(b.streams.map((s) => [s.id, s.name, s.spaces.map((p) => p.place.id)])).toEqual([['s:one', 'One', ['b', 'a']], ['s:two', 'Two', ['c']], ])
  expect(b.streams[0].spaces[1].tasks.map((t) => t.task.id)).toEqual(['A-1', 'A-2'])
})

test('a parent takes its most urgent child: a blocked reviewer makes its task and stream need you', () => {
  const b = boardOf(snap())
  const c1 = b.streams[1].spaces[0].tasks[0]
  expect(c1.agent?.address).toBe('vm/t8')
  expect(c1.helpers.map((h) => [h.agent.address, h.title, h.kids.map((k) => k.agent.address)])).toEqual([['vm/t9', 'Reviewer · Codex', ['vm/t10']]])
  expect([c1.level, b.streams[1].spaces[0].level, b.streams[1].level]).toEqual(['need', 'need', 'need'])
  expect(b.streams[0].spaces.map((p) => p.level)).toEqual(['need', 'stalled'])
})

test('queued tasks name the open tasks they wait for', () => {
  const a2 = boardOf(snap()).streams[0].spaces[1].tasks[1]
  expect(a2.after.map((t) => t.id)).toEqual(['A-1'])
})

test('needs you: tasks that ask first, then Guides waiting, then Ready; each with its stream and reason', () => {
  expect(boardOf(snap()).needs.map((n) => [n.stream, n.kind, n.task?.id ?? n.place.id, n.why])).toEqual([
    ['One', 'ask', 'B-1', 'Which provider?'],
    ['Two', 'ask', 'C-1', 'Reviewer · Codex needs you'],
    ['One', 'guide', 'b', 'Merge the two lists?'],
    ['One', 'ready', 'B-2', 'Ready for review'],
  ])
})

test('agents with no space or task are listed apart', () => {
  expect(boardOf(snap()).other.map((a) => a.address)).toEqual(['t20'])
})

test('the fleet: every live agent a row, indented by where it fits, each opening its own chat', () => {
  const rows = fleetRows(snap())
  expect(rows.map((r) => [r.depth, r.kind, r.role ?? '', r.name, r.chat ?? ''])).toEqual([
    [0, 'stream', '', 'One', ''],
    [1, 'agent', 'Guide', 'beta', 'b'],
    [2, 'agent', 'Worker', 'Task B-1', 'B-1/worker'],
    [2, 'task', '', 'Task B-2', 'B-2/worker'],
    [1, 'agent', 'Guide', 'alpha', 'a'],
    [2, 'agent', 'Worker', 'Task A-1', 'A-1/worker'],
    [3, 'agent', 'Worker', 'Another worker', 't:t3'],
    [2, 'task', '', 'Task A-2', 'A-2/worker'],
    [0, 'stream', '', 'Two', ''],
    [1, 'space', 'Guide', 'gamma', 'c'],
    [2, 'agent', 'Worker', 'Task C-1', 'C-1/worker'],
    [3, 'agent', 'Reviewer', 'Reviewer · Codex', 't:vm/t9'],
    [4, 'agent', 'Helper', 'Sub-agent', 't:vm/t10'],
    [0, 'stream', '', 'Other agents', ''],
    [1, 'agent', 'Agent', 'scratch', 't:t20'],
  ])
  // every live agent has exactly one row
  expect(rows.filter((r) => r.agent).map((r) => r.agent!.address).sort()).toEqual(snap().agents!.map((a) => a.address).sort())
  expect(rows.find((r) => r.name === 'Task A-2')?.after?.map((t) => t.id)).toEqual(['A-1'])
})

test('folding a row hides the rows under it, and only those', () => {
  const rows = fleetRows(snap())
  expect(unfolded(rows, { 's:s:one': true, 'vm/t8': true }).map((r) => r.name)).toEqual(['One', 'Two', 'gamma', 'Task C-1', 'Other agents', 'scratch'])
})

test('no agent is ever dropped: a Guide\'s own sub-agents and reviewer, a second Guide, a worker on a done task', () => {
  const base = snap()
  const s = { ...base, agents: [...base.agents!,
    agent('t30', 'working', { place: 'a', parent: 't1' }),
    agent('t31', 'blocked', { role: 'helper', place: 'a', parent: 't1' }),
    agent('t32', 'idle', { role: 'guide', place: 'a' }),
    agent('t33', 'idle', { role: 'worker', task: 'A-3', place: 'a' }),
    agent('t34', 'working', { place: 'old' }),
  ] } as Snapshot
  const rows = fleetRows(s)
  const shown = rows.filter((r) => r.agent).map((r) => r.agent!.address)
  expect(shown.sort()).toEqual(s.agents!.map((a) => a.address).sort())
  expect(rows.filter((r) => r.place === 'a' && r.depth === 2 && r.kind === 'agent' && !r.task).map((r) => [r.agent!.address, r.role])).toEqual([['t32', 'Guide'], ['t30', 'Helper'], ['t31', 'Helper']])
  expect(rows.find((r) => r.agent?.address === 't33')?.task?.id).toBe('A-3')
  expect(boardOf(s).other.map((a) => a.address)).toEqual(['t20', 't34'])
})
