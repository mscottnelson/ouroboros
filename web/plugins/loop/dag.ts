// The loop as a tree, from the knowledge graph's `loop` scope alone (service/graph.ts): Okeanos, the Guide of Guides, at
// the root; its streams; each space's Guide; the tasks a Guide oversees (its agent's parent, whatever space the task is
// in); a task's live subagents. A task and its worker are one node. What has left (state gone) and finished tasks with
// no live agent are left out.
export type GNode = { id: string; kind: string; scope: string; state?: string; machine?: string; name?: string; title?: string; space?: string; address?: string }
export type GEdge = { from: string; type: string; to: string }
export type Graph = { at: number; nodes: GNode[]; edges: GEdge[] }

export type Level = 'need' | 'ready' | 'work' | 'queued' | 'idle' | 'stopped'
export const LEVEL_WORD: Record<Level, string> = { need: 'Needs you', ready: 'Ready', work: 'Working', queued: 'Queued', idle: 'Idle', stopped: 'Stopped' }
const RANK: Record<Level, number> = { need: 5, ready: 4, work: 3, queued: 2, idle: 1, stopped: 0 }

export interface DagNode { id: string; kind: 'okeanos' | 'stream' | 'guide' | 'task' | 'subagent'; label: string; role: string; level: Level; machine?: string; kids: DagNode[]; g?: GNode; task?: string; after?: string[] }

/** an agent's own state (hc's status, or the graph's live and gone) */
const ofAgent = (s?: string): Level => (s === 'working' ? 'work' : s === 'blocked' || s === 'error' ? 'need' : !s || s === 'gone' ? 'stopped' : 'idle')
/** a task with its worker: the worker waiting on you first, then what the task list says, then what the worker does */
function ofTask(state: string | undefined, agent: GNode | undefined): Level {
  const a = ofAgent(agent?.state)
  if (a === 'need') return 'need'
  if (state === 'ready') return 'ready'
  if (state === 'queued' || state === 'todo' || state === 'scheduled') return 'queued'
  if (state === 'done' || state === 'archived') return 'idle'
  return a
}
const top = (ls: Level[], or: Level): Level => ls.reduce((m, l) => (RANK[l] > RANK[m] ? l : m), or)

export function dagOf(g: Graph): DagNode {
  const N = new Map(g.nodes.map((n) => [n.id, n]))
  const out = (id: string, type: string) => g.edges.filter((e) => e.from === id && e.type === type).map((e) => N.get(e.to)).filter((n): n is GNode => !!n)
  const into = (id: string, type: string) => g.edges.filter((e) => e.to === id && e.type === type).map((e) => N.get(e.from)).filter((n): n is GNode => !!n)
  const gone = (n: GNode) => n.state === 'gone'

  const subs = (parent: string, task: string, seen: Set<string>): DagNode[] =>
    out(parent, 'oversees').filter((n) => (n.kind === 'subagent' || n.kind === 'agent') && !gone(n) && !seen.has(n.id)).map((n) => {
      seen.add(n.id)
      return { id: n.id, kind: 'subagent', label: n.name || n.address || 'Subagent', role: 'Subagent', level: ofAgent(n.state), machine: n.machine, kids: subs(n.id, task, seen), g: n, task }
    })
  const taskNode = (t: GNode): DagNode | null => {
    const agent = out(t.id, 'oversees').find((n) => n.kind === 'agent')
    if (gone(t) || ((t.state === 'done' || t.state === 'archived') && (!agent || gone(agent)))) return null
    const key = t.id.replace(/^task:/, '')
    const kids = agent ? subs(agent.id, key, new Set([agent.id])) : []
    const after = out(t.id, 'after').map((n) => n.id)
    return { id: t.id, kind: 'task', label: t.title || key, role: key, level: ofTask(t.state, agent), machine: t.machine, kids, g: t, task: key, ...(after.length ? { after } : {}) }
  }
  const guideNode = (n: GNode): DagNode | null => {
    const kids = out(n.id, 'oversees').filter((t) => t.kind === 'task').map(taskNode).filter((x): x is DagNode => !!x)
    if (gone(n) && !kids.length) return null
    return { id: n.id, kind: 'guide', label: n.name || n.address || 'Guide', role: 'Guide', level: ofAgent(n.state), machine: n.machine, kids, g: n }
  }

  const ok = N.get('okeanos')
  const guides = g.nodes.filter((n) => n.kind === 'guide')
  const streams = new Map<string, DagNode>()
  const loose: DagNode[] = []
  for (const gn of guides) {
    const d = guideNode(gn)
    if (!d) continue
    const stream = [...out(gn.id, 'in-stream'), ...out(gn.id, 'in-space').flatMap((s) => out(s.id, 'in-stream'))][0]
    if (!stream) { loose.push(d); continue }
    const s = streams.get(stream.id) ?? { id: stream.id, kind: 'stream' as const, label: stream.name || stream.id.replace(/^stream:/, ''), role: 'Stream', level: 'idle' as Level, machine: stream.machine, kids: [], g: stream }
    s.kids.push(d)
    streams.set(stream.id, s)
  }
  const all = (n: DagNode): Level[] => [n.level, ...n.kids.flatMap(all)]
  for (const s of streams.values()) s.level = top(s.kids.flatMap(all), 'stopped')
  // a task no Guide oversees (its Guide not known yet) still shows, under Okeanos
  const orphans = g.nodes.filter((n) => n.kind === 'task' && !into(n.id, 'oversees').some((p) => p.kind === 'guide' || p.kind === 'okeanos')).map(taskNode).filter((x): x is DagNode => !!x)
  const own = ok ? out(ok.id, 'oversees').filter((t) => t.kind === 'task').map(taskNode).filter((x): x is DagNode => !!x) : []
  return { id: 'okeanos', kind: 'okeanos', label: 'Okeanos', role: 'Guide of Guides', level: ok ? ofAgent(ok.state) : 'stopped', machine: ok?.machine, kids: [...streams.values(), ...loose, ...own, ...orphans], g: ok }
}

export const flat = (n: DagNode): DagNode[] => [n, ...n.kids.flatMap(flat)]

/** where a click goes: a Guide's chat (its space), a task's card and chat, a subagent's own chat beside its task */
export type Target = { place: string } | { task: string; chat?: string }
export function targetOf(n: DagNode): Target | null {
  if (n.kind === 'okeanos' || n.kind === 'guide') return n.g?.space ? { place: n.g.space } : null
  if (n.kind === 'task') return { task: n.task! }
  if (n.kind === 'subagent') return { task: n.task!, chat: `t:${n.g?.address}` }
  return null
}

/* ---------- layout: a row per level, top to bottom (Okeanos, streams, Guides, tasks, subagents), a slot per leaf, a
   parent centred over its children; a stream is a band over its subtree, with a gap before the next partition. Width
   grows with the count, height only with subagent nesting. ---------- */

const ROW_OF: Partial<Record<DagNode['kind'], number>> = { okeanos: 0, stream: 1, guide: 2, task: 3 }

/** slot: a leaf's width; row: one level's height; w, h: a node; gap: between partitions */
export interface Metrics { slot: number; row: number; w: number; h: number; gap: number }
export const FULL: Metrics = { slot: 150, row: 56, w: 140, h: 34, gap: 24 }
export const DENSE: Metrics = { slot: 10, row: 13, w: 7, h: 7, gap: 8 }
export interface Box { n: DagNode; x: number; y: number }
export interface Link { from: Box; to: Box; after?: boolean }
export interface Band { n: DagNode; x: number; y: number; w: number; h: number }
export interface Layout { m: Metrics; boxes: Box[]; links: Link[]; bands: Band[]; w: number; h: number }

export function layout(root: DagNode, m: Metrics = FULL): Layout {
  const boxes: Box[] = [], links: Link[] = [], bands: Band[] = []
  const pad = m.gap / 4 // a band's margin round its subtree
  let x = pad
  const place = (n: DagNode, parent: number): Box => {
    const row = ROW_OF[n.kind] ?? parent + 1
    const from = x
    const kids = n.kids.map((k, i) => {
      if (n.kind === 'okeanos' && i && (k.kind === 'stream' || n.kids[i - 1].kind === 'stream')) x += m.gap
      return place(k, row)
    })
    const b = { n, x: kids.length ? (kids[0].x + kids[kids.length - 1].x) / 2 : (x += m.slot) - m.slot, y: row * m.row }
    if (n.kind === 'stream') bands.push({ n, x: from - pad, y: b.y - pad, w: x - (m.slot - m.w) - from + 2 * pad, h: 0 })
    boxes.push(b)
    for (const k of kids) links.push({ from: b, to: k })
    return b
  }
  place(root, -1)
  const by = new Map(boxes.map((b) => [b.n.id, b]))
  for (const b of boxes) for (const id of b.n.after ?? []) { const to = by.get(id); if (to) links.push({ from: b, to, after: true }) }
  const h = Math.max(...boxes.map((b) => b.y)) + m.h
  for (const b of bands) b.h = h + pad - b.y
  return { m, boxes, links, bands, w: x - (m.slot - m.w) + pad, h }
}
