// The Adopt sessions modal (Settings › Adopt sessions, the palette, and once on first run from the Tasks plugin):
// your own Claude Code and Codex sessions on this machine, by folder; pick some, name them, Adopt. Each becomes a task
// in its folder's space (a new space where the folder has none) whose agent resumes it (service/adopt.ts).
import { useEffect, useState } from 'react'
import { getState } from '@client/kernel.ts'
import { openForm } from '@client/overlay.tsx'
import { toast } from '@client/toasts.ts'
import { Btn, Empty } from '@client/ui.tsx'
import { ago, cliName, groupsOf, itemsOf, picksOf, TITLE_MAX, type Pick, type Session } from './groups.ts'
import './adopt.css'

const H = { 'x-ouroboros': '1', 'content-type': 'application/json' }

export async function listSessions(offer = false): Promise<{ sessions: Session[]; offered?: boolean; error?: string }> {
  try {
    return await (await fetch(`api/adopt${offer ? '?offer=1' : ''}`, { headers: H })).json()
  } catch {
    return { sessions: [], error: "Ouroboros didn't answer. Try again." }
  }
}

const post = async (body: unknown) => {
  try {
    return await (await fetch('api/adopt', { method: 'POST', headers: H, body: JSON.stringify(body) })).json()
  } catch {
    return { error: "Ouroboros didn't answer. Try again." }
  }
}

/** local spaces a session can go to: id and name */
function spaceChoices(): { id: string; name: string }[] {
  const snap = getState().snap
  if (!snap) return []
  return snap.places.filter((p) => !p.archived && p.machine === snap.host && /^[\w.-]+$/.test(p.id)).map((p) => ({ id: p.id, name: p.name }))
}

export function AdoptBody({ close, firstRun, got }: { close: () => void; firstRun?: boolean; got: { sessions: Session[]; error?: string } | null }) {
  const rows = got?.sessions ?? []
  const [picks, setPicks] = useState<Record<string, Pick>>(() => picksOf(rows))
  useEffect(() => setPicks(picksOf(rows)), [got])
  const [busy, setBusy] = useState(false)
  const set = (id: string, p: Partial<Pick>) => setPicks((x) => ({ ...x, [id]: { ...x[id], ...p } }))
  const items = itemsOf(rows, picks)
  const spaces = spaceChoices()
  const later = () => {
    if (firstRun) void post({ dismiss: true })
    close()
  }
  const adopt = async () => {
    setBusy(true)
    const r = await post({ items })
    setBusy(false)
    if (r.error) return void toast(r.error, { tone: 'error' })
    const bad = (r.done ?? []).filter((d: { ok: boolean }) => !d.ok)
    const ok = (r.done ?? []).length - bad.length
    close()
    if (ok) toast(`Adopted ${ok} ${ok === 1 ? 'session' : 'sessions'}: each is a task now.`, { tone: 'ok' })
    if (bad.length) toast(`${bad.length} weren't adopted: ${bad[0].error}`, { tone: 'error' })
  }
  return (
    <div className="adopt">
      <h2>Adopt sessions</h2>
      <p>
        {firstRun ? 'You have Claude Code and Codex sessions on this machine. ' : ''}
        Each one you pick becomes a task that picks up where it left off, with its whole history. Running ones aren't listed.
      </p>
      {!got ? (
        <p className="hint">Looking for sessions…</p>
      ) : got.error ? (
        <Empty title="Couldn't list sessions">{got.error}</Empty>
      ) : !rows.length ? (
        <Empty title="Nothing to adopt">No Claude Code or Codex sessions from the last two weeks that aren't running or tasks already.</Empty>
      ) : (
        <div className="adopt-list">
          {groupsOf(rows).map((g) => {
            const all = g.rows.every((r) => picks[r.session]?.on)
            return (
              <section key={g.cwd}>
                <label className="adopt-folder">
                  <input type="checkbox" checked={all} onChange={() => g.rows.forEach((r) => set(r.session, { on: !all }))} aria-label={`All in ${g.name}`} />
                  <b>{g.name}</b>
                  <span className="adopt-where">{g.cwd}</span>
                </label>
                {g.rows.map((r) => {
                  const p = picks[r.session]
                  if (!p) return null
                  return (
                    <div className={`adopt-row${p.on ? ' on' : ''}`} key={r.session}>
                      <input type="checkbox" checked={p.on} onChange={() => set(r.session, { on: !p.on })} aria-label={`Adopt ${r.title}`} />
                      <div className="adopt-main">
                        <input className="inp" value={p.title} maxLength={TITLE_MAX} aria-label="Title" onChange={(e) => set(r.session, { title: e.target.value })} />
                        <div className="adopt-said">{r.said}</div>
                        <div className="adopt-meta">
                          {cliName(r.agent)} · {ago(r.at)} ·{' '}
                          <select value={p.space} aria-label="Space" onChange={(e) => set(r.session, { space: e.target.value })}>
                            <option value="">New space: {g.name}</option>
                            {spaces.map((s) => <option key={s.id} value={s.id}>#{s.name}</option>)}
                            {r.space && !spaces.some((s) => s.id === r.space) && <option value={r.space}>#{r.space_name}</option>}
                          </select>
                        </div>
                      </div>
                    </div>
                  )
                })}
              </section>
            )
          })}
        </div>
      )}
      <div className="acts">
        <Btn onClick={later}>{firstRun ? 'Not now' : 'Cancel'}</Btn>
        <Btn kind="pri" disabled={!items.length || busy} onClick={() => void adopt()}>
          {busy ? 'Adopting…' : items.length ? `Adopt ${items.length}` : 'Adopt'}
        </Btn>
      </div>
    </div>
  )
}

/** the modal: it lists the sessions once open (or shows what the first-run check already found) */
export function openAdopt(opts: { firstRun?: boolean; found?: { sessions: Session[] } } = {}) {
  openForm(
    function Form({ close }) {
      const [got, setGot] = useState<{ sessions: Session[]; error?: string } | null>(opts.found ?? null)
      useEffect(() => {
        if (!opts.found) void listSessions().then(setGot)
      }, [])
      return <AdoptBody close={close} firstRun={opts.firstRun} got={got} />
    },
    { wide: true, label: 'Adopt sessions', ...(opts.firstRun ? { onClose: () => void post({ dismiss: true }) } : {}) },
  )
}
