// What the Adopt modal shows and sends: the sessions grouped by folder (newest folder first), and the rows picked as
// the service takes them (service/adopt.ts itemOf).

export type Session = { agent: 'claude' | 'codex'; session: string; cwd: string; title: string; said: string; at: number; space: string | null; space_name: string | null }
export type Group = { cwd: string; name: string; space: string | null; spaceName: string | null; rows: Session[] }
/** per session: picked, its title, and the space it goes to ("" a new space at its folder) */
export type Pick = { on: boolean; title: string; space: string }

export const TITLE_MAX = 30

export function groupsOf(rows: Session[]): Group[] {
  const by = new Map<string, Group>()
  for (const r of [...rows].sort((a, b) => b.at - a.at)) {
    const g = by.get(r.cwd) ?? { cwd: r.cwd, name: r.cwd.replace(/\/+$/, '').split('/').pop() || r.cwd, space: r.space, spaceName: r.space_name, rows: [] }
    g.rows.push(r)
    by.set(r.cwd, g)
  }
  return [...by.values()]
}

export const picksOf = (rows: Session[]): Record<string, Pick> =>
  Object.fromEntries(rows.map((r) => [r.session, { on: false, title: r.title, space: r.space ?? '' }]))

export function itemsOf(rows: Session[], picks: Record<string, Pick>) {
  return rows
    .filter((r) => picks[r.session]?.on)
    .map((r) => ({ agent: r.agent, session: r.session, cwd: r.cwd, title: (picks[r.session].title.trim() || r.title).slice(0, TITLE_MAX), space: picks[r.session].space || null }))
}

/** "Claude Code · 3 hours ago" */
export function ago(at: number, now = Date.now()): string {
  const m = Math.max(0, Math.round((now - at) / 60000))
  const w = m < 1 ? 'just now' : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`
  return w
}
export const cliName = (a: Session['agent']) => (a === 'codex' ? 'Codex' : 'Claude Code')

/** the first-run offer: no tasks yet, the service's check not seen before, and sessions to adopt */
export const offerNow = (tasks: number, got: { sessions: unknown[]; offered?: boolean; error?: string }) => tasks === 0 && !got.offered && !got.error && got.sessions.length > 0
