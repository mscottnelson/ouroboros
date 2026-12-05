// The scope on screen (shared/scope.ts): the one the selection names, unless widened or narrowed since (ui.scope).
// The loop graph's one poll lives here: the Tasks pane scopes by it and the minimap draws it.
import { useEffect, useMemo, useState } from 'react'
import { getState, has, setUI, useSnap, useUI } from './kernel.ts'
import { makeFeed } from '@plugins/loop/feed.ts'
import type { Graph } from '@plugins/loop/dag.ts'
import { elsewhere, knownScope, scopeTasks, selectionScope, widenTo, type ScopeGraph } from '@shared/scope.ts'
import type { UI } from './kernel.ts'
import type { Snapshot } from '@shared/types.ts'

export const graphFeed = makeFeed(
  async (since) => (await fetch(`api/graph${since === undefined ? '' : `?since=${since}`}`, { headers: { 'x-ouroboros': '1' } })).json(),
  (f) => setTimeout(() => (typeof document !== 'undefined' && document.visibilityState === 'hidden' ? document.addEventListener('visibilitychange', f, { once: true }) : f()), 4_000),
)

/** the loop's graph while something shows it (null until read, or with the loop plugin off) */
export function useGraph(): { graph: Graph | null; error: string } {
  const [, bump] = useState(0)
  const on = has('loop')
  useEffect(() => (on ? graphFeed.watch(() => bump((n) => n + 1)) : undefined), [on])
  return on ? graphFeed.now() : { graph: null, error: '' }
}

export const scopeOf = (snap: Snapshot, ui: Pick<UI, 'at' | 'task' | 'scope'>) => knownScope(snap, ui.scope) ?? selectionScope(snap, ui.at, ui.task)

/** the scope on screen, the tasks it holds (null: all) and what needs you outside it */
export function useScope() {
  const snap = useSnap()
  const at = useUI((u) => u.at), task = useUI((u) => u.task), picked = useUI((u) => u.scope)
  const { graph } = useGraph()
  return useMemo(() => {
    if (!snap) return null
    const id = scopeOf(snap, { at, task, scope: picked })
    const ids = scopeTasks(snap, graph as ScopeGraph | null, id)
    return { id, ids, graph: graph as ScopeGraph | null, away: elsewhere(snap, ids) }
  }, [snap, graph, at, task, picked])
}

/** show a scope in the Tasks pane: a wider one than an open task's closes the task, back to the list */
export function setScope(id: string) {
  const { snap, ui } = getState()
  if (!snap) return
  const leave = ui.task && id !== `task:${ui.task}`
  const next = { at: ui.at, task: leave ? null : ui.task, scope: null }
  setUI({ ...(leave ? { task: null } : {}), pane: ui.pane ?? 'tasks', scope: selectionScope(snap, next.at, next.task) === id ? null : id })
}

/** "+N elsewhere": widen to the smallest scope that holds what needs you */
export function widenToAway(snap: Snapshot, s: NonNullable<ReturnType<typeof useScope>>) {
  setScope(widenTo(snap, s.graph, s.id, s.away))
}

/** the scope's tasks now, outside a component (the phone bar's count) */
export function scopeIdsNow(snap: Snapshot) {
  const g = has('loop') ? (graphFeed.now().graph as ScopeGraph | null) : null
  return scopeTasks(snap, g, scopeOf(snap, getState().ui))
}
