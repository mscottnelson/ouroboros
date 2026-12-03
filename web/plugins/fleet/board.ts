// Fleet's model, from the snapshot alone: streams (the sidebar's groups) → spaces → tasks → each task's
// agent and its helpers (hc parent links), what needs the person, and the live agents counted. A parent takes its most
// urgent child's level, as Herdr's Agents panel does (blocked over working over idle).
import type { LiveAgent, Need, Place, Snapshot, Task } from '@shared/types.ts'
import { machineName } from '@shared/types.ts'
import { spaceName, taskLine, tstate } from '@shared/view.ts'
import { waitOf, type Wait } from '@shared/needs-you.ts'

export type Level = 'need' | 'stalled' | 'ready' | 'work' | 'wait' | 'idle'
const RANK: Record<Level, number> = { need: 5, stalled: 4, ready: 3, work: 2, wait: 1, idle: 0 }
export const top = (ls: Level[], or: Level = 'idle'): Level => ls.reduce((m, l) => (RANK[l] > RANK[m] ? l : m), or)
const ofAgent = (a: LiveAgent | undefined): Level => (!a ? 'idle' : a.state === 'blocked' ? 'need' : a.state === 'stalled' ? 'stalled' : a.state === 'working' ? 'work' : 'idle')
const ofTask = (t: Task): Level => ({ ask: 'need', ready: 'ready', working: 'work', next: 'wait', done: 'idle', archived: 'idle' } as const)[tstate(t)]

export interface HelperNode { agent: LiveAgent; title: string; kids: HelperNode[]; level: Level }
export interface TaskNode { task: Task; agent?: LiveAgent; helpers: HelperNode[]; after: Task[]; level: Level }
/** kids: what its Guide started (sub-agents, a reviewer) and any second Guide still live there */
export interface SpaceNode { place: Place; name: string; guide?: LiveAgent; kids: HelperNode[]; tasks: TaskNode[]; level: Level; agents: number }
export interface StreamNode { id: string; name: string; emoji?: string; spaces: SpaceNode[]; level: Level; agents: Count; needs: number }
/** wait: why a task waits, as the Tasks panel splits Needs you (needs-you.ts waitOf) */
export interface NeedRow { kind: 'ask' | 'guide' | 'ready'; stream: string; place: Place; task?: Task; why: string; at: number; wait?: Wait }
export interface Count { working: number; idle: number; blocked: number; stalled: number }
export interface Board { counts: Count & { total: number; machines: { name: string; n: number }[] }; needs: NeedRow[]; streams: StreamNode[]; other: LiveAgent[] }

const count = (as: LiveAgent[]): Count => ({ working: as.filter((a) => a.state === 'working').length, idle: as.filter((a) => a.state === 'idle').length, blocked: as.filter((a) => a.state === 'blocked').length, stalled: as.filter((a) => a.state === 'stalled').length })
const byLevel = <T extends { level: Level }>(xs: T[]) => xs.map((x, i) => [x, i] as const).sort(([a, i], [b, j]) => RANK[b.level] - RANK[a.level] || i - j).map(([x]) => x)

/** the task an `after` id names: the same id, or the same on the waiting task's machine ("vm:SHOP-3") */
function afterOf(snap: Snapshot, t: Task): Task[] {
  const machine = t.id.includes(':') ? t.id.slice(0, t.id.indexOf(':') + 1) : ''
  return (t.after ?? []).map((id) => snap.tasks.find((x) => x.id === id || x.id === machine + id)).filter((x): x is Task => !!x && x.status !== 'done')
}

export function boardOf(snap: Snapshot): Board {
  const agents = snap.agents ?? []
  // a task's helpers hang under its workers; a Guide's own (no task) under the Guide
  const helpersOf = (t: Task | undefined, parent: string | undefined, seen: Set<string>): HelperNode[] =>
    agents.filter((a) => (t ? a.task === t.id && a.role === 'helper' : !a.task && a.role !== 'guide') && a.parent === parent && !seen.has(a.address)).map((a) => {
      seen.add(a.address)
      const kids = helpersOf(t, a.address, seen)
      return { agent: a, title: t?.subagents?.find((s) => s.chat === `t:${a.address}`)?.title ?? a.name ?? 'Sub-agent', kids, level: top(kids.map((k) => k.level), ofAgent(a)) }
    })
  const taskNode = (t: Task): TaskNode => {
    const workers = agents.filter((a) => a.task === t.id && a.role === 'worker')
    const agent = workers.find((a) => a.state === 'blocked') ?? workers.find((a) => a.state === 'stalled') ?? workers[0]
    const seen = new Set<string>(agent ? [agent.address] : [])
    // a second live worker on the same task (a restart that left the old one up) still gets its own row
    const others: HelperNode[] = workers.filter((w) => w !== agent).map((w) => ({ agent: w, title: 'Another worker', kids: [], level: ofAgent(w) }))
    for (const w of others) seen.add(w.agent.address)
    // helpers hang under any of its workers; one whose parent is gone still shows, at the top
    const helpers = [...others, ...workers.flatMap((w) => helpersOf(t, w.address, seen)), ...agents.filter((a) => a.task === t.id && a.role === 'helper' && !seen.has(a.address) && !agents.some((p) => p.address === a.parent && p.task === t.id)).flatMap((a) => helpersOf(t, a.parent, seen))]
    return { task: t, agent, helpers, after: t.status === 'queued' ? afterOf(snap, t) : [], level: top([ofTask(t), ofAgent(agent), ...helpers.map((h) => h.level)]) }
  }
  const spaceNode = (p: Place): SpaceNode => {
    const guides = agents.filter((a) => a.role === 'guide' && a.place === p.id)
    const guide = guides.find((a) => a.state === 'blocked') ?? guides[0]
    const seen = new Set<string>()
    const kids = [...guides.filter((g) => g !== guide).map((g) => ({ agent: g, title: 'Another Guide', kids: [], level: ofAgent(g) })), ...guides.flatMap((g) => helpersOf(undefined, g.address, seen))]
    // a done or archived task still shows while an agent of its own is live
    const tasks = byLevel(snap.tasks.filter((t) => t.place === p.id && ((!t.archived && t.status !== 'done') || agents.some((a) => a.task === t.id))).map(taskNode))
    return { place: p, name: spaceName(snap, p), guide, kids, tasks, level: top([p.needs ? 'need' : ofAgent(guide), ...kids.map((k) => k.level), ...tasks.map((t) => t.level)]), agents: agents.filter((a) => a.place === p.id).length }
  }
  const shown = snap.places.filter((p) => !p.archived)
  const groups = (snap.sections ?? []).filter((s) => s.id !== 'pinned')
  const grouped = new Set(groups.flatMap((s) => s.spaces))
  const streams: StreamNode[] = [...groups.map((s) => ({ id: s.id, name: s.name, emoji: s.emoji, ids: s.spaces })), { id: '', name: 'Ungrouped', emoji: undefined, ids: shown.filter((p) => !grouped.has(p.id)).map((p) => p.id) }]
    .map(({ ids, ...s }) => {
      // a space with no agent running and no task open adds nothing to a view of the agents
      const spaces = byLevel(ids.map((id) => shown.find((p) => p.id === id)).filter((p): p is Place => !!p).map(spaceNode).filter((p) => p.guide || p.kids.length || p.tasks.length || p.place.needs))
      const mine = agents.filter((a) => a.place && ids.includes(a.place))
      return { ...s, spaces, level: top(spaces.map((p) => p.level)), agents: count(mine), needs: 0 }
    })
    .filter((s) => s.spaces.length)

  const streamOf = (place: string) => streams.findIndex((s) => s.spaces.some((p) => p.place.id === place))
  const needs: NeedRow[] = []
  for (const s of streams) for (const p of s.spaces) {
    if (p.place.needs) {
      const n = snap.needs?.find((x: Need) => x.place === p.place.id && !x.task)
      needs.push({ kind: 'guide', stream: s.name, place: p.place, why: n?.question?.title ?? n?.text ?? 'Its Guide waits for you', at: n?.at ?? p.place.changedAt ?? 0 })
    }
    for (const t of p.tasks) {
      const st = tstate(t.task)
      if (st === 'ready') needs.push({ kind: 'ready', stream: s.name, place: p.place, task: t.task, why: taskLine(t.task), at: t.task.needsAt ?? 0 })
      else if (t.level === 'need') {
        const h = st === 'ask' || t.agent?.state === 'blocked' ? null : findNeed(t.helpers)
        const wait = waitOf(snap, t.task) ?? undefined
        needs.push({ kind: 'ask', stream: s.name, place: p.place, task: t.task, why: h ? `${h.title} needs you` : taskLine(t.task) || 'Waits for you', at: t.task.needsAt ?? 0, ...(wait ? { wait } : {}) })
      }
    }
  }
  const KIND = { ask: 0, guide: 1, ready: 2 }
  needs.sort((a, b) => KIND[a.kind] - KIND[b.kind] || streamOf(a.place.id) - streamOf(b.place.id) || a.at - b.at)
  for (const s of streams) s.needs = needs.filter((n) => n.stream === s.name).length

  const all = count(agents), per = new Map<string, number>()
  for (const a of agents) { const m = machineName(snap.machines, a.machine ?? snap.host); per.set(m, (per.get(m) ?? 0) + 1) }
  // every agent shows exactly once: whatever no stream placed is listed apart
  const shownOnce = new Set<string>()
  const mark = (hs: HelperNode[]) => { for (const h of hs) { shownOnce.add(h.agent.address); mark(h.kids) } }
  for (const s of streams) for (const p of s.spaces) {
    if (p.guide) shownOnce.add(p.guide.address)
    mark(p.kids)
    for (const t of p.tasks) { if (t.agent) shownOnce.add(t.agent.address); mark(t.helpers) }
  }
  return {
    counts: { total: agents.length, ...all, machines: [...per].map(([name, n]) => ({ name, n })).sort((a, b) => b.n - a.n) },
    needs, streams,
    other: agents.filter((a) => !shownOnce.has(a.address)),
  }
}

function findNeed(hs: HelperNode[]): HelperNode | null {
  for (const h of hs) { if (h.agent.state === 'blocked') return h; const k = findNeed(h.kids); if (k) return k }
  return null
}

/** One line of the Fleet: a stream's heading, or an agent (or a task with no agent yet), indented by where it fits:
 *  stream › space's Guide › task's worker › its helpers. `chat`: the chat a tap opens. */
export interface FleetRow {
  key: string
  depth: number
  /** space: a space whose Guide isn't running; task: a task with no agent yet */
  kind: 'stream' | 'agent' | 'space' | 'task'
  level: Level
  /** stream: its name; agent: the space's, the task's or the helper's */
  name: string
  emoji?: string
  role?: 'Guide' | 'Worker' | 'Reviewer' | 'Helper' | 'Agent'
  agent?: LiveAgent
  task?: Task
  place?: string
  chat?: string
  /** the CLI and model, when known */
  runs?: string
  /** what it does now, or what it waits for ("after X") */
  line?: string
  after?: Task[]
  /** a stream heading's counts */
  count?: Count & { needs: number }
  /** rows under it (for folding) */
  kids: number
}

const words = (cli?: string, model?: string) => [cli && cli[0].toUpperCase() + cli.slice(1), model].filter(Boolean).join(' · ') || undefined

export function fleetRows(snap: Snapshot, b: Board = boardOf(snap)): FleetRow[] {
  const out: FleetRow[] = []
  const add = (r: Omit<FleetRow, 'kids'>) => { const row = { ...r, kids: 0 }; out.push(row); return row }
  const helper = (t: Task | undefined, place: string, h: HelperNode, depth: number): number => {
    const r = add({ key: h.agent.address, depth, kind: 'agent', level: h.level, name: h.title, role: h.agent.role === 'worker' ? 'Worker' : h.agent.role === 'guide' ? 'Guide' : /review/i.test(h.title) ? 'Reviewer' : 'Helper', agent: h.agent, task: t, place, chat: `t:${h.agent.address}`, runs: words(h.agent.cli), line: h.agent.line })
    const at = out.length
    for (const k of h.kids) helper(t, place, k, depth + 1)
    r.kids = out.length - at
    return r.kids + 1
  }
  for (const s of b.streams) {
    const head = add({ key: `s:${s.id}`, depth: 0, kind: 'stream', level: s.level, name: s.name, emoji: s.emoji, count: { ...s.agents, needs: s.needs } })
    const at = out.length
    for (const p of s.spaces) {
      const g = p.guide
      const pr = add({ key: g ? g.address : `p:${p.place.id}`, depth: 1, kind: g ? 'agent' : 'space', level: p.level, name: p.name, role: 'Guide', agent: g, place: p.place.id, chat: p.place.chat, runs: words(g?.cli ?? p.place.agent?.kind, p.place.agent?.modelLabel), line: g?.line ?? (p.place.needs ? 'Waits for you' : undefined) })
      const pat = out.length
      for (const h of p.kids) helper(undefined, p.place.id, h, 2)
      for (const t of p.tasks) {
        const a = t.agent, settings = t.task.agent?.settings
        const tr = add({ key: a ? a.address : `t:${t.task.id}`, depth: 2, kind: a ? 'agent' : 'task', level: t.level, name: t.task.name, role: a ? 'Worker' : undefined, agent: a, task: t.task, place: t.task.place, chat: t.task.agent?.chat ?? `${t.task.id}/worker`,
          runs: words(a?.cli ?? settings?.kind ?? t.task.agent?.cli, settings?.modelLabel), line: taskLine(t.task) || a?.line || (t.task.status === 'queued' ? 'Queued' : t.task.status === 'todo' ? 'Up next' : undefined), after: t.after })
        const tat = out.length
        for (const h of t.helpers) helper(t.task, t.task.place, h, 3)
        tr.kids = out.length - tat
      }
      pr.kids = out.length - pat
    }
    head.kids = out.length - at
  }
  if (b.other.length) {
    const head = add({ key: 's:other', depth: 0, kind: 'stream', level: top(b.other.map(ofAgent)), name: 'Other agents', count: { ...count(b.other), needs: 0 } })
    for (const a of b.other) add({ key: a.address, depth: 1, kind: 'agent', level: ofAgent(a), name: a.name || a.address, role: 'Agent', agent: a, place: a.place, chat: `t:${a.address}`, runs: words(a.cli), line: a.line })
    head.kids = b.other.length
  }
  return out
}

/** the rows left showing when some are folded: a folded row hides the rows under it */
export function unfolded(rows: FleetRow[], folded: Record<string, boolean>): FleetRow[] {
  const out: FleetRow[] = []
  for (let i = 0; i < rows.length; i++) {
    out.push(rows[i])
    if (folded[rows[i].key]) i += rows[i].kids
  }
  return out
}
