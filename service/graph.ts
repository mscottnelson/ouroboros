// The loop DAG minimap's feed (web/plugins/loop): the knowledge graph's `loop` scope, read only through its contract
// (`ouroboros-task graph`): `changes` says whether anything moved, `graph` gives the scope. Until the scheduler's pass
// syncs the graph (K2), a page watching it has it synced here, at most every SYNC_MS.
type Run = (cmd: string[]) => Promise<{ code: number; stdout: string; stderr: string }>
export type LoopGraph = { at: number; nodes: unknown[]; edges: unknown[] }

const SYNC_MS = 5_000

export function loopFeed(run: Run, now: () => number = Date.now) {
  let last: LoopGraph | null = null
  let synced = -Infinity
  let busy: Promise<void> | null = null
  let error = ''
  const ask = async (...args: string[]) => {
    const r = await run(['ouroboros-task', 'graph', ...args])
    const out = JSON.parse(r.stdout || '{}')
    if (r.code !== 0 || out.error) throw new Error(out.error || r.stderr.trim().split('\n').pop() || 'The graph did not answer.')
    return out
  }
  async function refresh() {
    try {
      if (now() - synced >= SYNC_MS) {
        synced = now()
        await ask('sync')
      }
      const c = await ask('changes', ...(last ? ['--since', String(last.at)] : []))
      if (!last || c.changed) last = await ask('graph', '--scope', 'loop')
      error = ''
    } catch (e) {
      error = (e as Error).message
    }
  }
  /** the loop's graph, or only its `at` when the page already has that one; pages share one refresh at a time */
  return async function read(since?: number): Promise<LoopGraph | { at: number } | { error: string }> {
    busy ??= refresh().finally(() => (busy = null))
    await busy
    if (!last) return { error: error || 'The graph did not answer.' }
    return since === last.at ? { at: last.at } : last
  }
}
