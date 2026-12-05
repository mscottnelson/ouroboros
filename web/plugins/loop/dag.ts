// The loop as a tree, from the knowledge graph's `loop` scope alone (service/graph.ts): Okeanos, the Guide of Guides, at
// the root; its streams; each space's Guide; the tasks a Guide oversees (its agent's parent, whatever space the task is
// in); a task's live subagents. A task and its worker are one node. What has left (state gone) and finished tasks with
// no live agent are left out.
/** a live agent's context, as ouroboros-task's context.py puts it on its node: tokens used (none: just compacted, not
 *  reported since) of its window (none: its log doesn't say, a Claude Code session under 200K with no 1M model named),
 *  how many times it was compacted, the last one's time (ms) and kind (none: its CLI's log doesn't say, Codex) */
export type AgentContext = { used?: number; window?: number; compactions: number; compacted_at?: number; compacted_how?: 'auto' | 'manual' }
export type GNode = { id: string; kind: string; scope: string; state?: string; machine?: string; name?: string; title?: string; space?: string; address?: string; context?: AgentContext }
export type GEdge = { from: string; type: string; to: string }
export type Graph = { at: number; nodes: GNode[]; edges: GEdge[] }

export type Level = 'need' | 'ready' | 'work' | 'queued' | 'idle' | 'stopped'
export const LEVEL_WORD: Record<Level, string> = { need: 'Needs you', ready: 'Ready', work: 'Working', queued: 'Queued', idle: 'Idle', stopped: 'Stopped' }
const RANK: Record<Level, number> = { need: 5, ready: 4, work: 3, queued: 2, idle: 1, stopped: 0 }

export interface DagNode { id: string; kind: 'okeanos' | 'stream' | 'guide' | 'task' | 'subagent'; label: string; role: string; level: Level; machine?: string; kids: DagNode[]; g?: GNode; task?: string; after?: string[]; ctx?: AgentContext }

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
      return { id: n.id, kind: 'subagent', label: n.name || n.address || 'Subagent', role: 'Subagent', level: ofAgent(n.state), machine: n.machine, kids: subs(n.id, task, seen), g: n, task, ...ctxOf(n) }
    })
  const taskNode = (t: GNode): DagNode | null => {
    const agent = out(t.id, 'oversees').find((n) => n.kind === 'agent')
    if (gone(t) || ((t.state === 'done' || t.state === 'archived') && (!agent || gone(agent)))) return null
    const key = t.id.replace(/^task:/, '')
    const kids = agent ? subs(agent.id, key, new Set([agent.id])) : []
    const after = out(t.id, 'after').map((n) => n.id)
    return { id: t.id, kind: 'task', label: t.title || key, role: key, level: ofTask(t.state, agent), machine: t.machine, kids, g: t, task: key, ...(after.length ? { after } : {}), ...ctxOf(agent) }
  }
  const guideNode = (n: GNode): DagNode | null => {
    const kids = out(n.id, 'oversees').filter((t) => t.kind === 'task').map(taskNode).filter((x): x is DagNode => !!x)
    if (gone(n) && !kids.length) return null
    return { id: n.id, kind: 'guide', label: n.name || n.address || 'Guide', role: 'Guide', level: ofAgent(n.state), machine: n.machine, kids, g: n, ...ctxOf(n) }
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
  return { id: 'okeanos', kind: 'okeanos', label: 'Okeanos', role: 'Guide of Guides', level: ok ? ofAgent(ok.state) : 'stopped', machine: ok?.machine, kids: [...streams.values(), ...loose, ...own, ...orphans], g: ok, ...ctxOf(ok) }
}

/** a node's context while its agent is there (a gone agent's is stale) */
const ctxOf = (n?: GNode) => (n?.context && n.state !== 'gone' && (n.context.used || n.context.compactions) ? { ctx: n.context } : {})

/** the context of a task's agent (by its key), or of a space's Guide (by its place id; Okeanos for `everything`) */
export function contextOf(g: Graph | null, at: { task?: string; place?: string; everything?: boolean }): AgentContext | undefined {
  if (!g) return undefined
  if (at.task) {
    const ids = new Set(g.edges.filter((e) => e.from === `task:${at.task}` && e.type === 'oversees').map((e) => e.to))
    return ctxOf(g.nodes.find((n) => n.kind === 'agent' && ids.has(n.id))).ctx
  }
  const guide = g.nodes.find((n) => (n.kind === 'guide' || n.kind === 'okeanos') && at.place && n.space === at.place)
    ?? (at.everything ? g.nodes.find((n) => n.kind === 'okeanos') : undefined)
  return ctxOf(guide).ctx
}

/** how full, in whole percent, when its size and window are both known */
export const pctOf = (c: AgentContext): number | null => (c.used && c.window ? Math.min(100, Math.round((c.used / c.window) * 100)) : null)
/** "31%", or "63k" when the window isn't known, or '' */
export const sizeWords = (c: AgentContext) => { const p = pctOf(c); return p !== null ? `${p}%` : c.used ? kTok(c.used) : '' }
const kTok = (n: number) => (n >= 1_000_000 ? `${+(n / 1_000_000).toFixed(1)}M` : `${Math.round(n / 1000)}k`)
/** when it was last compacted: "10:14", a day back "Fri 10:14", or '' */
function lastAt(c: AgentContext, now: number): string {
  if (!c.compacted_at) return ''
  const at = new Date(c.compacted_at)
  return `${new Date(now).toDateString() === at.toDateString() ? '' : `${at.toLocaleDateString('en', { weekday: 'short' })} `}${at.getHours()}:${String(at.getMinutes()).padStart(2, '0')}`
}
/** "compacted 2× · auto 10:14" (a day back: "Fri 10:14"), or '' when it never was */
export function compactedWords(c: AgentContext, now = Date.now()): string {
  if (!c.compactions) return ''
  const time = lastAt(c, now)
  return [`compacted ${c.compactions}×`, [c.compacted_how, time].filter(Boolean).join(' ')].filter(Boolean).join(' · ')
}
/** what a screen reader hears: "Context 31% full, 62k of 200k tokens, compacted 2×, last automatically at 10:14" */
export function contextLabel(c: AgentContext, now = Date.now()): string {
  const how = c.compacted_how === 'auto' ? ' automatically' : c.compacted_how === 'manual' ? ' by hand' : ''
  const last = lastAt(c, now)
  const p = pctOf(c)
  const size = p !== null ? `${p}% full, ${kTok(c.used!)} of ${kTok(c.window!)} tokens` : c.used ? `${kTok(c.used)} tokens` : 'size not reported since'
  return `Context ${size}${c.compactions ? `, compacted ${c.compactions}×${last || how ? `, last${how}${last ? ` at ${last}` : ''}` : ''}` : ', never compacted'}`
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
