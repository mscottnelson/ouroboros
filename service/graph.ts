// The loop DAG minimap's feed (web/plugins/loop): the knowledge graph's `loop` scope, read only through its contract
// (`ouroboros-task graph`): `changes` says whether anything moved, `graph` gives the scope. The scheduler syncs the
// graph once a minute; a page watching it wants it fresher, so it is synced here too, at most every SYNC_MS.
import { spawn } from './spawn.ts'

type Run = (cmd: string[]) => Promise<{ code: number; stdout: string; stderr: string }>
export type LoopGraph = { at: number; nodes: unknown[]; edges: unknown[] }

const SYNC_MS = 5_000
const WAIT_MS = 20_000

/** a command that is killed once it has run for `ms` (an `hc` that never answers must not hold the feed) */
export async function runFor(cmd: string[], ms = WAIT_MS) {
  let p: ReturnType<typeof spawn<'ignore', 'pipe', 'pipe'>>
  try { p = spawn(cmd, { stdout: 'pipe', stderr: 'pipe', stdin: 'ignore' }) }
  catch (e) { return { code: 127, stdout: '', stderr: String(e) } }
  const kill = setTimeout(() => p.kill(), ms)
  const [stdout, stderr] = await Promise.all([new Response(p.stdout).text(), new Response(p.stderr).text()])
  const code = await p.exited
  clearTimeout(kill)
  return { code, stdout, stderr }
}

export function loopFeed(run: Run, now: () => number = Date.now, wait = WAIT_MS) {
  let last: LoopGraph | null = null
  let synced = -Infinity
  let busy: Promise<void> | null = null
  let error = ''
  const ask = async (...args: string[]) => {
    let timer: ReturnType<typeof setTimeout> | undefined
    const late = new Promise<never>((_, no) => (timer = setTimeout(() => no(new Error("The graph didn't answer in time.")), wait)))
    try {
      const r = await Promise.race([run(['ouroboros-task', 'graph', ...args]), late])
      const out = JSON.parse(r.stdout || '{}')
      if (r.code !== 0 || out.error) throw new Error(out.error || r.stderr.trim().split('\n').pop() || "The graph didn't answer.")
      return out
    } finally { clearTimeout(timer) }
  }
  async function refresh() {
    try {
      if (now() - synced >= SYNC_MS) {
        synced = now()
        await ask('sync')
      }
      const c = await ask('changes', ...(last ? ['--since', String(last.at)] : []))
      if (!last || c.changed || c.at < last.at) last = await ask('graph', '--scope', 'loop')
      error = ''
    } catch (e) {
      error = (e as Error).message
    }
  }
  /** the loop's graph, or only its `at` when the page already has that one; with `error` when this refresh failed
   *  (the graph is then the last one read); pages share one refresh at a time */
  return async function read(since?: number): Promise<(LoopGraph | { at: number }) & { error?: string } | { error: string }> {
    busy ??= refresh().finally(() => (busy = null))
    await busy
    if (!last) return { error: error || "The graph didn't answer." }
    const body = since === last.at ? { at: last.at } : last
    return error ? { ...body, error } : body
  }
}
