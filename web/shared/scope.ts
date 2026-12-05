// Scope follows selection (docs/ouroboros.md): what is selected names a node of the loop's tree, and the Tasks pane,
// its counts and its filter's choices hold only that node's subtree. A scope's id is the graph's own: `okeanos`,
// `stream:<section id>`, `space:<place id>` (its Guide), `task:<task id>`.
import type { Snapshot, Task } from './types.ts'
import { everything, isEverything, spaceLabel, taskInSpace, tstate } from './view.ts'
import { taskAlerts } from './needs-you.ts'

export type ScopeGraph = { nodes: { id: string; kind: string; space?: string; name?: string }[]; edges: { from: string; type: string; to: string }[] }

/** the knowledge graph's `subtree(id, edge)`, as the contract answers it (ouroboros_task/graph.py): the node and what
 *  it oversees, all the way down. test/fixtures/scope-graph.json holds both to the same answers. */
export function subtree(g: ScopeGraph, id: string, edge = 'oversees'): Set<string> {
  const have = new Set(g.nodes.map((n) => n.id))
  const down = new Map<string, string[]>()
  for (const e of g.edges) if (e.type === edge) down.set(e.from, [...(down.get(e.from) ?? []), e.to])
  const ids = new Set<string>()
  const todo = [id]
  while (todo.length) {
    const i = todo.pop()!
    if (ids.has(i) || !have.has(i)) continue
    ids.add(i)
    todo.push(...(down.get(i) ?? []))
  }
  return ids
}

export const OKEANOS = 'okeanos'

/** a scope's node in the graph and back: the snapshot names a section `s:<id>`, the graph its stream `stream:<id>` */
export const toGraph = (scope: string) => scope.replace(/^stream:s:/, 'stream:')
export const fromGraph = (id: string) => (id.startsWith('stream:') ? `stream:s:${id.slice(7)}` : id)

/** the scope the selection names: an open task's, else the space shown (Everything is Okeanos) */
export function selectionScope(snap: Snapshot, at: string, task: string | null): string {
  if (task && snap.tasks.some((t) => t.id === task)) return `task:${task}`
  return !at || isEverything(snap, at) || !snap.places.some((p) => p.id === at) ? OKEANOS : `space:${at}`
}

const sectionsOf = (snap: Snapshot) => (snap.sections ?? []).filter((s) => s.id !== 'pinned')

/** a stream's spaces, its nested streams' included */
function streamSpaces(snap: Snapshot, id: string, seen = new Set<string>()): string[] {
  if (seen.has(id)) return []
  seen.add(id)
  const all = sectionsOf(snap)
  const s = all.find((x) => x.id === id)
  return [...(s?.spaces ?? []), ...all.filter((x) => x.parent === id).flatMap((x) => streamSpaces(snap, x.id, seen))]
}

/** the tasks a scope holds, by id, or null for every task (Okeanos). The graph's subtree, joined with what the
 *  snapshot already knows (a space's own tasks, a stream's spaces'): a remote machine's tasks are not in this
 *  machine's graph, and with no graph (the loop plugin off, not read yet) the snapshot alone still scopes. */
export function scopeTasks(snap: Snapshot, g: ScopeGraph | null, scope: string): Set<string> | null {
  if (scope === OKEANOS) return null
  const out = new Set<string>()
  const add = (id: string) => { if (g) for (const n of subtree(g, id)) if (n.startsWith('task:')) out.add(n.slice(5)) }
  if (scope.startsWith('task:')) {
    out.add(scope.slice(5))
    add(scope)
  } else if (scope.startsWith('space:')) {
    const sp = scope.slice(6)
    for (const t of snap.tasks) if (taskInSpace(t, sp)) out.add(t.id)
    for (const n of g?.nodes ?? []) if (n.kind === 'guide' && n.space === sp) add(n.id)
  } else if (scope.startsWith('stream:')) {
    const spaces = streamSpaces(snap, scope.slice(7))
    for (const t of snap.tasks) if (spaces.some((sp) => taskInSpace(t, sp))) out.add(t.id)
    add(toGraph(scope))
    for (const n of g?.nodes ?? []) if (n.kind === 'guide' && n.space && spaces.includes(n.space)) add(n.id)
  }
  return out
}

/** the spaces a scope holds, or null for every one (Okeanos) */
export function scopeSpaces(snap: Snapshot, scope: string): Set<string> | null {
  if (scope === OKEANOS) return null
  if (scope.startsWith('stream:')) return new Set(streamSpaces(snap, scope.slice(7)))
  if (scope.startsWith('space:')) return new Set([scope.slice(6)])
  const t = snap.tasks.find((x) => x.id === scope.slice(5))
  return new Set(t ? [t.place] : [])
}

/** the tasks of a list a scope holds */
export const inScope = (tasks: Task[], ids: Set<string> | null) => (ids ? tasks.filter((t) => ids.has(t.id)) : tasks)

export type Crumb = { id: string; label: string }

/** the breadcrumb: Okeanos › stream(s) › Guide › task. A task's Guide is its space's. */
export function trail(snap: Snapshot, scope: string): Crumb[] {
  const out: Crumb[] = [{ id: OKEANOS, label: 'Okeanos' }]
  const streams = (id: string | undefined) => {
    const chain: Crumb[] = []
    const seen = new Set<string>()
    for (let s = sectionsOf(snap).find((x) => x.id === id); s && !seen.has(s.id); s = sectionsOf(snap).find((x) => x.id === s!.parent)) {
      seen.add(s.id)
      chain.unshift({ id: `stream:${s.id}`, label: s.name })
    }
    return chain
  }
  const space = (sp: string) => {
    if (!sp || isEverything(snap, sp) || !snap.places.some((p) => p.id === sp)) return []
    return [...streams(sectionsOf(snap).find((s) => s.spaces.includes(sp))?.id), { id: `space:${sp}`, label: spaceLabel(snap, sp) }]
  }
  if (scope.startsWith('stream:')) return [...out, ...streams(scope.slice(7))]
  if (scope.startsWith('space:')) return [...out, ...space(scope.slice(6))]
  if (scope.startsWith('task:')) {
    const t = snap.tasks.find((x) => x.id === scope.slice(5))
    return t ? [...out, ...space(t.place), { id: scope, label: t.name }] : out
  }
  return out
}

/** a task needs the person: Needs you or Ready, or its agent's alert (needsCount's rule) */
export function needsYou(snap: Snapshot, alerting = taskAlerts(snap)) {
  return (t: Task) => { const s = tstate(t); return s === 'ask' || s === 'ready' || (alerting.has(t.id) && s !== 'done' && s !== 'archived') }
}

/** what needs the person outside the scope: "+3 elsewhere" */
export function elsewhere(snap: Snapshot, ids: Set<string> | null): Task[] {
  if (!ids) return []
  const needs = needsYou(snap)
  return snap.tasks.filter((t) => !ids.has(t.id) && needs(t))
}

/** the smallest scope up the breadcrumb that holds every one of `want` (Okeanos at worst) */
export function widenTo(snap: Snapshot, g: ScopeGraph | null, scope: string, want: Task[]): string {
  const up = trail(snap, scope).reverse()
  for (const c of up) {
    const ids = scopeTasks(snap, g, c.id)
    if (!ids || want.every((t) => ids.has(t.id))) return c.id
  }
  return OKEANOS
}

/** a scope from a link, if it still names something here */
export function knownScope(snap: Snapshot, id: string | null | undefined): string | null {
  if (!id) return null
  if (id === OKEANOS) return id
  if (id.startsWith('stream:')) return sectionsOf(snap).some((s) => s.id === id.slice(7)) ? id : null
  if (id.startsWith('space:')) return snap.places.some((p) => p.id === id.slice(6)) && !isEverything(snap, id.slice(6)) ? id : null
  if (id.startsWith('task:')) return snap.tasks.some((t) => t.id === id.slice(5)) ? id : null
  return null
}

/** where going to a scope's own chat lands, if it has one: a Guide's space, Okeanos's Everything */
export function placeOfScope(snap: Snapshot, scope: string): string | null {
  if (scope === OKEANOS) return everything(snap)?.id ?? null
  return scope.startsWith('space:') ? scope.slice(6) : null
}
