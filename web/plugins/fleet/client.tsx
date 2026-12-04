// Fleet: every live agent at once and where it fits, each a tap from its own live chat. On a desktop it fills the
// window: one line per agent on the left (stream › space's Guide › task's worker › its helpers), up to three chats side
// by side on the right. On a phone it is the high level: the counts, what needs you, one line per stream; a stream opens
// its agents, an agent its chat. The agents come from herdr-core (snapshot.agents, service/streams.ts); chats are the
// app's own (views.messages and views.box), by their chat key. Read only on herdr-core: nothing here drives an agent.
import { useEffect, useMemo, useRef, useState } from 'react'
import { definePlugin, getState, registry, setUI, togglePane, useSnap, useUI, watchAlso, type Thread } from '@client/kernel.ts'
import { cx, I, IB } from '@client/ui.tsx'
import { closeTop } from '@client/overlay.tsx'
import { DraftMark } from '@client/drafts-ui.tsx'
import type { Snapshot } from '@shared/types.ts'
import { agoShort, statusWord } from '@shared/view.ts'
import { placeholderOf } from '@client/App.tsx'
import { boardOf, fleetRows, unfolded, type Board, type FleetRow, type Level } from './board.ts'
import './fleet.css'

/* ---------- what is kept on this device: open chats, pins and folds (localStorage "ouroboros.fleet") ---------- */

type Kept = { cols: string[]; pins: string[]; folded: Record<string, boolean> }
const KEY = 'ouroboros.fleet'
const MAX_COLS = 3
function load(): Kept {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? '{}')
    return { cols: Array.isArray(v.cols) ? v.cols.slice(0, MAX_COLS) : [], pins: Array.isArray(v.pins) ? v.pins : [], folded: v.folded && typeof v.folded === 'object' ? v.folded : {} }
  } catch {
    return { cols: [], pins: [], folded: {} }
  }
}
let kept: Kept = typeof localStorage === 'undefined' ? { cols: [], pins: [], folded: {} } : load()
const listeners = new Set<() => void>()
function keep(next: Partial<Kept>) {
  kept = { ...kept, ...next }
  try { localStorage.setItem(KEY, JSON.stringify(kept)) } catch { /* a private window */ }
  for (const l of listeners) l()
}
function useKept(): Kept {
  const [, bump] = useState(0)
  useEffect(() => { const l = () => bump((n) => n + 1); listeners.add(l); return () => void listeners.delete(l) }, [])
  return kept
}

/** a click opens an agent's chat in a column of its own: beside the others, replacing the oldest unpinned one once
 *  three are open; one already open stays where it is */
export function openChat(chat: string) {
  if (kept.cols.includes(chat)) return
  let cols = [...kept.cols, chat]
  while (cols.length > MAX_COLS) {
    const drop = cols.find((c) => c !== chat && !kept.pins.includes(c)) ?? cols[0]
    cols = cols.filter((c) => c !== drop)
  }
  keep({ cols })
}
const closeChat = (chat: string) => keep({ cols: kept.cols.filter((c) => c !== chat), pins: kept.pins.filter((c) => c !== chat) })
const togglePin = (chat: string) => keep({ pins: kept.pins.includes(chat) ? kept.pins.filter((c) => c !== chat) : [...kept.pins, chat] })
const toggleFold = (key: string) => keep({ folded: { ...kept.folded, [key]: !kept.folded[key] } })

const openFleet = () => setUI({ pane: 'fleet', task: null, art: null, artWide: false, drawer: false, search: false })

/* ---------- words and marks ---------- */

const STATE_WORD: Record<string, string> = { working: 'Working', idle: 'Idle', blocked: 'Needs you', stalled: 'Stalled' }
/** the Tasks panel's split of Needs you (needs-you.ts) */
const WAIT_WORD = { asks: 'Asks you', stopped: 'Stopped', reply: 'Your reply' } as const
const LEVEL_WORD: Record<Level, string> = { need: 'Needs you', stalled: 'Stalled', ready: 'Ready', work: 'Working', wait: 'Waiting', idle: 'Idle' }
/** its mark's level: an agent by its own state, a task with no agent by the task's, a heading by its most urgent row */
const markOf = (r: FleetRow): Level => (r.agent && r.kind !== 'stream' ? ({ blocked: 'need', stalled: 'stalled', working: 'work', idle: r.level === 'ready' ? 'ready' : 'idle' } as const)[r.agent.state] : r.level)
const wordOf = (r: FleetRow) => (r.kind === 'stream' ? LEVEL_WORD[r.level] : r.agent ? STATE_WORD[r.agent.state] : r.task ? statusWord(r.task).word : 'Not running')

function Mark({ level, label }: { level: Level; label: string }) {
  return <span className={cx('fmark', `fm-${level}`)} role="img" aria-label={label} />
}

function useNow() {
  const [now, setNow] = useState(Date.now)
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 15_000); return () => clearInterval(t) }, [])
  return now
}

function countWords(c: { working: number; blocked: number; stalled: number; idle: number; needs?: number }) {
  const waits = c.needs ?? c.blocked
  return [waits && `${waits} ${c.needs === undefined ? 'needs' : waits === 1 ? 'waits on' : 'wait on'} you`, c.stalled && `${c.stalled} stalled`, c.working && `${c.working} working`, c.idle && `${c.idle} idle`].filter(Boolean).join(' · ') || 'No agents running'
}

/** the counts strip: running, working, needs you, stalled (idle last), measured from herdr-core, and by machine */
function Counts({ b, compact }: { b: Board; compact?: boolean }) {
  const c = b.counts
  return (
    <div className={cx('fcounts', compact && 'compact')}>
      <span className="fbig"><b>{c.total}</b> running</span>
      <span className="fc fm-work-t"><b>{c.working}</b> working</span>
      <span className={cx('fc', c.blocked > 0 && 'fm-need-t')}><b>{c.blocked}</b> needs you</span>
      <span className={cx('fc', c.stalled > 0 && 'fm-stalled-t')}><b>{c.stalled}</b> stalled</span>
      <span className="fc"><b>{c.idle}</b> idle</span>
      {c.machines.length > 1 && <span className="fmach">{c.machines.map((m) => `${m.name} ${m.n}`).join(' · ')}</span>}
    </div>
  )
}

/* ---------- one row ---------- */

function RowLine({ r, now, open, onOpen, phone }: { r: FleetRow; now: number; open: boolean; onOpen: (r: FleetRow) => void; phone?: boolean }) {
  const folded = !!kept.folded[r.key]
  const fold = r.kids > 0 && (
    <button type="button" className="ffold" aria-expanded={!folded} aria-label={folded ? `Show the ${r.kids} under ${r.name}` : `Fold ${r.name}`} onClick={(e) => { e.stopPropagation(); toggleFold(r.key) }}>
      <I n={folded ? 'right' : 'down'} c="s16" />
    </button>
  )
  if (r.kind === 'stream')
    return (
      <div className="frow fstream" style={{ paddingLeft: 4 }}>
        {fold || <span className="ffold" />}
        <Mark level={r.level} label={LEVEL_WORD[r.level]} />
        <span className="fname">{r.emoji && <span className="femo">{r.emoji}</span>}{r.name}</span>
        <span className="fline">{r.count ? countWords(r.count) : ''}{folded && r.kids ? ` · ${r.kids} folded` : ''}</span>
      </div>
    )
  const word = wordOf(r)
  const since = r.agent?.since ? agoShort(r.agent.since, now) : ''
  const line = r.after?.length ? `Starts after ${r.after.map((t) => t.name).join(', ')}` : r.line
  return (
    <div className={cx('frow', open && 'on', !r.agent && 'dim')} style={{ paddingLeft: 4 + r.depth * (phone ? 10 : 16) }}>
      {fold || <span className="ffold" />}
      <button type="button" className="fhit" aria-current={open || undefined} onClick={() => onOpen(r)} disabled={!r.chat}>
        <Mark level={markOf(r)} label={word} />
        {phone ? (
          <span className="fnt">
            <span className="fname">{r.name}</span>
            <span className="fline">{[r.role, line || word].filter(Boolean).join(' · ')}</span>
          </span>
        ) : (
          <>
            <span className="fname">{r.name}</span>
            {r.role && <span className="frole">{r.role}</span>}
            <span className="fline">{line || word}</span>
          </>
        )}
        {r.chat && <DraftMark chat={r.chat} open={open} />}
        {!phone && r.runs && <span className="fruns">{r.runs}</span>}
        <span className="fsince">{folded && r.kids ? `+${r.kids}` : since}</span>
      </button>
    </div>
  )
}

/* ---------- a chat: the app's own, in a column ---------- */

/** the thread a row's chat is drawn as: its task's or its space's, else a terminal's own */
function threadOf(snap: Snapshot, chat: string, rows: FleetRow[]): Thread {
  const r = rows.find((x) => x.chat === chat)
  const task = r?.task && r.chat === (r.task.agent?.chat ?? `${r.task.id}/worker`) ? r.task : undefined
  const space = snap.places.find((p) => p.chat === chat)
  // a terminal's own chat (a helper, an agent with no task) is in no space: its space's cards (Ready, hands) aren't its
  return { chat, place: space?.id ?? (task ? task.place : ''), task, where: 'pane' }
}

function ChatCol({ snap, chat, rows, back }: { snap: Snapshot; chat: string; rows: FleetRow[]; back?: () => void }) {
  useEffect(() => watchAlso(chat), [chat])
  const thread = threadOf(snap, chat, rows)
  const r = rows.find((x) => x.chat === chat)
  const Messages = registry.views.messages
  const Box = registry.views.box
  // a reply goes where the app already takes one: a space's Guide and a task's agent
  const replies = !!thread.task || snap.places.some((p) => p.chat === chat)
  const pinned = kept.pins.includes(chat)
  return (
    <section className="fchat" aria-label={r?.name ?? chat}>
      <header className="fchead">
        {back && <IB icon="back" label="Back" onClick={back} />}
        {r && <Mark level={markOf(r)} label={wordOf(r)} />}
        <div className="fct">
          <div className="fctn">{r?.name ?? chat}</div>
          <div className="fcts">{[r?.role, r ? wordOf(r) : '', r?.runs].filter(Boolean).join(' · ')}</div>
        </div>
        {!back && <IB icon="pin" label={pinned ? 'Unpin' : 'Pin'} pressed={pinned} onClick={() => togglePin(chat)} />}
        {!back && <IB icon="x" label="Close" onClick={() => closeChat(chat)} />}
      </header>
      <div className="scroll" data-scroll={`fleet:${chat}`}>
        <div className="msgs">{Messages && <Messages thread={thread} />}</div>
      </div>
      {replies && Box && <div className="foot"><Box thread={thread} placeholder={placeholderOf(snap, thread)} /></div>}
    </section>
  )
}

/* ---------- desktop: the whole window ---------- */

function DesktopFleet() {
  const ui = useUI()
  const snap = useSnap()
  const k = useKept()
  const now = useNow()
  const board = useMemo(() => (snap ? boardOf(snap) : null), [snap])
  const rows = useMemo(() => (snap && board ? fleetRows(snap, board) : []), [snap, board])
  if (!snap || !board || ui.phone || ui.pane !== 'fleet' || ui.settings || ui.search) return null
  const shown = unfolded(rows, k.folded)
  const cols = k.cols
  return (
    <div className={cx('fleet', cols.length ? `fc${cols.length}` : 'fwide')} role="dialog" aria-label="Fleet">
      <section className="flist">
        <header className="fhead">
          <div className="ftitle">Fleet</div>
          <Counts b={board} />
          <IB icon="x" label="Close Fleet" onClick={() => togglePane(null)} />
        </header>
        <div className="frows">
          {shown.map((r) => <RowLine key={r.key} r={r} now={now} open={!!r.chat && cols.includes(r.chat)} onOpen={(x) => x.chat && openChat(x.chat)} />)}
          {!rows.length && <div className="fempty">No agents running and no spaces yet.</div>}
        </div>
      </section>
      {cols.map((c) => <ChatCol key={c} snap={snap} chat={c} rows={rows} />)}
    </div>
  )
}

/* ---------- phone: the high level ---------- */

function PhoneFleet() {
  const snap = useSnap()
  const ui = useUI()
  const k = useKept()
  const now = useNow()
  const [stream, setStream] = useState<string | null>(null)
  const [chat, setChat] = useState<string | null>(null)
  const [allNeeds, setAllNeeds] = useState(false)
  const scroll = useRef<HTMLDivElement>(null)
  const board = useMemo(() => (snap ? boardOf(snap) : null), [snap])
  const rows = useMemo(() => (snap && board ? fleetRows(snap, board) : []), [snap, board])
  if (!snap || !board || !ui.phone) return null
  if (chat) return <ChatCol snap={snap} chat={chat} rows={rows} back={() => setChat(null)} />
  const open = (r: FleetRow) => r.chat && setChat(r.chat)
  if (stream) {
    const at = rows.findIndex((r) => r.key === stream)
    const head = rows[at]
    const mine = head ? unfolded(rows.slice(at + 1, at + 1 + head.kids), k.folded) : []
    return (
      <div className="fphone">
        <header className="fhead">
          <IB icon="back" label="Back to Fleet" onClick={() => setStream(null)} />
          <div className="ftitle">{head?.emoji ? `${head.emoji} ` : ''}{head?.name ?? 'Fleet'}</div>
        </header>
        <div className="frows" ref={scroll}>
          {head?.count && <div className="fsub">{countWords(head.count)}</div>}
          {mine.map((r) => <RowLine key={r.key} r={{ ...r, depth: r.depth - 1 }} now={now} open={false} onOpen={open} phone />)}
        </div>
      </div>
    )
  }
  return (
    <div className="fphone">
      <header className="fhead"><div className="ftitle">Fleet</div></header>
      <div className="frows" ref={scroll}>
        <Counts b={board} compact />
        {board.needs.length > 0 && (
          <>
            <div className="fcap">Needs you · {board.needs.length}</div>
            {(allNeeds ? board.needs : board.needs.slice(0, 5)).map((n) => {
              const r = rows.find((x) => (n.task ? x.task?.id === n.task.id && x.depth === 2 : x.place === n.place.id && x.depth === 1))
              return (
                <button key={`${n.kind}:${n.task?.id ?? n.place.id}`} type="button" className="fneed" onClick={() => r?.chat && setChat(r.chat)}>
                  <Mark level={n.kind === 'ready' ? 'ready' : 'need'} label={n.kind === 'ready' ? 'Ready' : 'Needs you'} />
                  <span className="fnt">
                    <span className="fname">{n.task?.name ?? r?.name ?? n.place.name}</span>
                    <span className="fline">{[n.stream, n.wait && !n.why.startsWith(WAIT_WORD[n.wait]) && WAIT_WORD[n.wait], n.why].filter(Boolean).join(' · ')}</span>
                  </span>
                </button>
              )
            })}
            {board.needs.length > 5 && <button type="button" className="fmore" onClick={() => setAllNeeds(!allNeeds)}>{allNeeds ? 'Show fewer' : `Show all ${board.needs.length}`}</button>}
          </>
        )}
        <div className="fcap">Streams</div>
        {rows.filter((r) => r.kind === 'stream').map((r) => (
          <button key={r.key} type="button" className="fneed" onClick={() => setStream(r.key)}>
            <Mark level={r.level} label={LEVEL_WORD[r.level]} />
            <span className="fnt">
              <span className="fname">{r.emoji && <span className="femo">{r.emoji}</span>}{r.name}</span>
              <span className="fline">{r.count ? countWords(r.count) : ''}</span>
            </span>
            <I n="right" c="s16 c-mute" />
          </button>
        ))}
      </div>
    </div>
  )
}

function FleetButton() {
  const on = useUI((u) => u.pane === 'fleet')
  return <IB icon="agent" label="Fleet" pressed={on} onClick={() => (getState().ui.pane === 'fleet' ? togglePane(null) : openFleet())} />
}

export default definePlugin({
  name: 'fleet',
  setup(reg) {
    reg.commands.push({ id: 'fleet.open', title: 'Open Fleet', area: 'Go to', icon: 'agent', words: 'agents streams running working needs you dag board', run: () => (getState().ui.pane === 'fleet' ? togglePane(null) : openFleet()) })
    reg.header.push({ order: 5, phone: false, View: FleetButton })
    reg.bar.push({ order: 5, pane: 'fleet', label: 'Fleet', icon: 'agent', count: (snap) => (snap.agents ? boardOf(snap).needs.length : 0) })
    // the phone's Fleet is a pane; a desktop's fills the window over everything (overlays), its pane left empty
    reg.panes.push({ id: 'fleet', View: PhoneFleet })
    reg.overlays.push(DesktopFleet)
    // Escape closes what is open over Fleet first (a menu, a dialog), then Fleet itself
    reg.keys.push({ order: 50, handle: (e) => {
      const ui = getState().ui
      if (e.key !== 'Escape' || ui.phone || ui.pane !== 'fleet' || ui.settings || ui.search) return false
      if (!closeTop()) togglePane(null)
      return true
    } })
  },
})
