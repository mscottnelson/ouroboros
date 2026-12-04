// The page's one poll of GET /api/graph while anything shows the loop: never two chains at once, and a failed refresh
// keeps the last graph with its error.
import type { Graph } from './dag.ts'

type Answer = Partial<Graph> & { at?: number; error?: string }

export function makeFeed(fetchGraph: (since?: number) => Promise<Answer>, later: (f: () => void) => unknown) {
  let graph: Graph | null = null
  let error = ''
  let running = false
  let waiting = false
  const listeners = new Set<() => void>()
  async function poll() {
    if (running) return
    running = true
    try {
      const r = await fetchGraph(graph?.at)
      error = r.error ?? ''
      if (r.nodes && r.edges && typeof r.at === 'number') graph = r as Graph
    } catch {
      error = "Ouroboros didn't answer."
    }
    running = false
    for (const l of listeners) l()
    if (listeners.size && !waiting) {
      waiting = true
      later(() => { waiting = false; if (listeners.size) void poll() })
    }
  }
  return {
    poll,
    now: () => ({ graph, error }),
    /** follow the feed; the first watcher starts the poll, the last one's leaving lets it end */
    watch(l: () => void) {
      listeners.add(l)
      if (!running && !waiting) void poll()
      return () => void listeners.delete(l)
    },
  }
}
