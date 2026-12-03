// The chat's two densities (Everything, Messages) and the Everything view of a turn: each thought and tool step as its
// own quiet line, in order with the messages, opening to what it ran and the head of what it printed; a helper's step
// opens to the helper's own turns, read again while open. Remembered per chat on this device.
import { useEffect, useState, useSyncExternalStore } from 'react'
import { I, cx } from '@client/ui.tsx'
import type { IconName } from '@client/icons.ts'
import type { ActivityAnswer, HelperEntry, StepKind, StepRow, TurnActivity } from '@shared/types.ts'

export type Density = 'everything' | 'messages'

const KEY = 'ouroboros.density'
const PHONE = '(max-width:767px)'
let chosen: Record<string, Density> = (() => {
  try { return JSON.parse(localStorage.getItem(KEY) ?? '{}') ?? {} } catch { return {} }
})()
const subs = new Set<() => void>()

/** a chat's density: the one chosen for it here, else Everything on a desktop and Messages on a phone (its newest step
 *  still shows on the working line) */
export function densityOf(chat: string, phone = typeof matchMedia === 'function' && matchMedia(PHONE).matches): Density {
  return chosen[chat] ?? (phone ? 'messages' : 'everything')
}

export function setDensity(chat: string, d: Density) {
  chosen = { ...chosen, [chat]: d }
  // at most 200 chats remembered, the newest kept
  const keys = Object.keys(chosen)
  if (keys.length > 200) chosen = Object.fromEntries(keys.slice(-200).map((k) => [k, chosen[k]!]))
  try { localStorage.setItem(KEY, JSON.stringify(chosen)) } catch { /* a private window: this visit only */ }
  for (const f of subs) f()
}

const listen = (f: () => void) => {
  subs.add(f)
  const mq = typeof matchMedia === 'function' ? matchMedia(PHONE) : null
  mq?.addEventListener?.('change', f)
  return () => {
    subs.delete(f)
    mq?.removeEventListener?.('change', f)
  }
}
export const useDensity = (chat: string) => useSyncExternalStore(listen, () => densityOf(chat), () => densityOf(chat, false))

/** Messages | Everything, at the top of the chat (it stays there while the chat scrolls) */
export function DensitySwitch({ chat }: { chat: string }) {
  const d = useDensity(chat)
  const opt = (v: Density, label: string) => (
    <button type="button" role="radio" aria-checked={d === v} className={cx(d === v && 'on')} onClick={() => setDensity(chat, v)}>{label}</button>
  )
  return (
    <div className="densityrow">
      <div className="density" role="radiogroup" aria-label="Show">
        {opt('messages', 'Messages')}
        {opt('everything', 'Everything')}
      </div>
    </div>
  )
}

/** what the Messages view keeps of a turn: its tool steps (a thought is no step), or nothing when it only thought */
export function toolsOnly(a: TurnActivity): TurnActivity | null {
  const rows = a.rows.filter((r) => r.kind !== 'think')
  return rows.length ? (rows.length === a.rows.length ? a : { ...a, rows }) : null
}

const ICON: Record<StepKind, IconName> = { run: 'term', read: 'doc', edit: 'pen', search: 'search', web: 'ext', agent: 'agent', think: 'dots', other: 'bolt' }
const clock = (at: number) => {
  const d = new Date(at)
  return `${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}:${String(d.getSeconds()).padStart(2, '0')}`
}

/** a turn in the Everything view: a line per thought and step */
export function Stream({ a, chat }: { a: TurnActivity; chat: string }) {
  return <>{a.rows.map((r) => <StepLine key={r.key} r={r} chat={chat} turn={a.id} />)}</>
}

const ask = async (q: Record<string, string>) => {
  const r = await fetch(`api/activity?${new URLSearchParams(q)}`, { headers: { 'x-ouroboros': '1' } })
  return (await r.json()) as ActivityAnswer
}

/** one thought or step: its line (and time); a tap opens what it ran, what it printed, a thought's words or a helper's
 *  own turns; long ones scroll in place */
export function StepLine({ r, chat, turn, nested = false }: { r: StepRow; chat: string; turn: string; nested?: boolean }) {
  const [open, setOpen] = useState(false)
  const opens = r.kind === 'think' ? !!r.thought : !nested || !!r.detail
  const words = (
    <>
      <I n={ICON[r.kind] ?? 'bolt'} c="s16" />
      <span className="ql">
        {r.text}
        {r.added || r.removed ? <span className="qm">{[r.added ? `+${r.added}` : '', r.removed ? `−${r.removed}` : ''].filter(Boolean).join(' ')}</span> : null}
        {r.at && !nested ? <span className="qm">{clock(r.at)}</span> : null}
      </span>
    </>
  )
  const kind = cx('step', r.kind === 'think' && 'think', nested && 'nested')
  if (!opens) return <div className={cx('fold quiet', kind)} data-step={r.key}>{words}</div>
  return (
    <>
      <button type="button" className={cx('fold quiet', kind)} data-step={r.key} aria-expanded={open} onClick={() => setOpen(!open)}>
        {words}
        <I n={open ? 'down' : 'right'} c="s16 qv" />
      </button>
      {open && (
        <div className={cx('quietb stepb', nested && 'nested')}>
          {r.kind === 'think' ? <p className="qt">{r.thought}</p> : <>
            {r.detail && <code className="qt stepc">{r.detail}</code>}
            {!nested && (r.helper ? <HelperTurns chat={chat} id={r.helper} /> : <Printed chat={chat} turn={turn} step={r.steps[0] ?? r.key} />)}
          </>}
        </div>
      )}
    </>
  )
}

/** the head of what a step printed, read from the log once it opens */
function Printed({ chat, turn, step }: { chat: string; turn: string; step: string }) {
  const [out, setOut] = useState<string | null | undefined>(undefined)
  useEffect(() => {
    let live = true
    ask({ chat, id: turn, what: 'turn' }).then((a) => {
      if (live) setOut('steps' in a ? a.steps.find((s) => s.id === step)?.out ?? null : null)
    }, () => live && setOut(null))
    return () => { live = false }
  }, [chat, turn, step])
  if (out === undefined) return <p className="qw">Loading…</p>
  if (out === null) return <p className="qw">Nothing printed yet.</p>
  return <pre className="qt stepo">{out}</pre>
}

/** a helper's own turns (Claude Code's in-process subagent): its brief, steps and words, read again every 3 s while
 *  open, so a running one streams */
function HelperTurns({ chat, id }: { chat: string; id: string }) {
  const [turns, setTurns] = useState<HelperEntry[] | null | undefined>(undefined)
  useEffect(() => {
    let live = true
    const look = () => ask({ chat, id, what: 'helper' }).then((a) => live && setTurns('helper' in a ? a.helper : null), () => {})
    void look()
    const t = setInterval(look, 3000)
    return () => {
      live = false
      clearInterval(t)
    }
  }, [chat, id])
  if (turns === undefined) return <p className="qw">Loading…</p>
  if (turns === null) return <p className="qw">Its own turns can't be read here.</p>
  if (!turns.length) return <p className="qw">Nothing yet.</p>
  return (
    <div className="helper">
      {turns.map((e) => ('step' in e ? <StepLine key={e.id} r={e.step} chat={chat} turn="" nested /> :
        <p key={e.id} className={cx('qt', e.who === 'brief' ? 'hbrief' : 'hsaid')}>{e.who === 'brief' ? `Asked: ${e.text}` : e.text}</p>))}
    </div>
  )
}
