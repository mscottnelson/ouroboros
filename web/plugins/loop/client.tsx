// The loop map: the loop as a tree from the knowledge graph (dag.ts), small at the list's foot like an editor's minimap,
// whole in a map with pan, zoom and a legend. A click on a node goes there. The graph comes from GET /api/graph
// (service/graph.ts), asked again every few seconds and sent again only when the graph's `changes` moved.
import { useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent } from 'react'
import { definePlugin, getState, go, has, openTask, setUI, useSnap } from '@client/kernel.ts'
import { openDialog } from '@client/overlay.tsx'
import { cx, IB } from '@client/ui.tsx'
import { everything, isEverything } from '@shared/view.ts'
import { openChat } from '../fleet/client.tsx'
import { makeFeed } from './feed.ts'
import { BOX_H, BOX_W, compactedWords, contextLabel, contextOf, dagOf, flat, layout, LEVEL_WORD, pctOf, sizeWords, targetOf, type AgentContext, type DagNode, type Graph, type Layout, type Level } from './dag.ts'
import './loop.css'

/* ---------- the feed: one poll for the page, while anything shows the map ---------- */

const feed = makeFeed(
  async (since) => (await fetch(`api/graph${since === undefined ? '' : `?since=${since}`}`, { headers: { 'x-ouroboros': '1' } })).json(),
  (f) => setTimeout(() => (typeof document !== 'undefined' && document.visibilityState === 'hidden' ? document.addEventListener('visibilitychange', f, { once: true }) : f()), 4_000),
)

function useGraph() {
  const [, bump] = useState(0)
  useEffect(() => feed.watch(() => bump((n) => n + 1)), [])
  return feed.now()
}

function useLayout() {
  const { graph: g, error: err } = useGraph()
  return { ...useMemo(() => { const root = dagOf(g ?? { at: 0, nodes: [], edges: [] }); return { root, lay: layout(root) } }, [g]), ready: !!g, error: err }
}

/* ---------- an agent's context: a small gauge, and when it was compacted ---------- */

/** a ring filled to how full its context is and its percent (its tokens when the window isn't known), then
 *  "compacted 2× · auto 10:14" (short: "2×") */
export function ContextGauge({ c, short }: { c: AgentContext; short?: boolean }) {
  const p = pctOf(c), r = 5, len = 2 * Math.PI * r
  const words = [sizeWords(c), short ? (c.compactions ? `${c.compactions}×` : '') : compactedWords(c)].filter(Boolean).join(' · ')
  return (
    <span className={cx('ctxg', heat(p))} role="img" aria-label={contextLabel(c)}>
      {p !== null && <svg viewBox="0 0 14 14" aria-hidden="true"><circle className="bg" cx={7} cy={7} r={r} /><circle className="fg" cx={7} cy={7} r={r} strokeDasharray={`${(len * p) / 100} ${len}`} transform="rotate(-90 7 7)" /></svg>}
      <span aria-hidden="true">{words}</span>
    </span>
  )
}
const heat = (p: number | null) => (p === null ? undefined : p >= 90 ? 'hot' : p >= 75 ? 'warm' : undefined)

/** after an agent's model line: a task's agent's gauge, or a space's Guide's; `line`: an open task's own line */
function AgentMark({ task, place, short, line }: { task?: string; place?: string; short?: boolean; line?: boolean }) {
  const { graph } = useGraph()
  const snap = useSnap()
  const c = contextOf(graph, { task, place, everything: !!(place && snap && isEverything(snap, place)) })
  if (!c) return null
  return line ? <div className="status ctxline"><ContextGauge c={c} /></div> : <><span aria-hidden="true"> · </span><ContextGauge c={c} short={short} /></>
}

/* ---------- going there ---------- */

export function goTo(n: DagNode, close?: () => void) {
  const t = targetOf(n)
  const snap = getState().snap
  if (!t || !snap) return
  close?.()
  if ('place' in t) {
    const p = snap.places.find((x) => x.id === t.place) ?? (n.kind === 'okeanos' ? everything(snap) : undefined)
    if (p) go(p.id)
    return
  }
  if (t.chat && has('fleet') && !getState().ui.phone) {
    setUI({ pane: 'fleet', task: null, art: null, artWide: false, drawer: false, search: false })
    openChat(t.chat)
    return
  }
  openTask(t.task)
}

const counts = (root: DagNode) => {
  const all = flat(root).filter((n) => n.kind !== 'stream')
  return { work: all.filter((n) => n.level === 'work').length, need: all.filter((n) => n.level === 'need').length }
}
const countWords = (c: { work: number; need: number }) => [c.need && `${c.need} need${c.need === 1 ? 's' : ''} you`, `${c.work} working`].filter(Boolean).join(' · ')

/* ---------- the drawing: one SVG for both, the minimap without words ---------- */

function Drawing({ lay, mini, onPick }: { lay: Layout; mini?: boolean; onPick?: (n: DagNode) => void }) {
  return (
    <>
      {lay.links.map((k, i) => {
        const x1 = k.from.x + BOX_W, y1 = k.from.y + BOX_H / 2, x2 = k.to.x, y2 = k.to.y + BOX_H / 2
        if (k.after) {
          const a = k.from.x + BOX_W, ay = k.from.y + BOX_H / 2, b = k.to.y + BOX_H / 2
          return mini ? null : <path key={i} className="lk after" d={`M${a} ${ay} C${a + 40} ${ay} ${a + 40} ${b} ${a} ${b}`} />
        }
        const mx = (x1 + x2) / 2
        return <path key={i} className={cx('lk', `l-${k.to.n.level}`)} d={`M${x1} ${y1} C${mx} ${y1} ${mx} ${y2} ${x2} ${y2}`} />
      })}
      {lay.boxes.map((b) => (
        <g key={b.n.id} className={cx('nd', `k-${b.n.kind}`, `l-${b.n.level}`)} transform={`translate(${b.x} ${b.y})`} data-node={b.n.id}
          {...(onPick && targetOf(b.n) ? { role: 'button', tabIndex: 0, 'aria-label': `${b.n.label}, ${b.n.role}, ${LEVEL_WORD[b.n.level]}${b.n.machine ? ` on ${b.n.machine}` : ''}${b.n.ctx ? `, ${contextLabel(b.n.ctx)}` : ''}`, onClick: () => onPick(b.n), onKeyDown: (e: React.KeyboardEvent) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onPick(b.n) } } } : {})}>
          <rect width={BOX_W} height={BOX_H} rx={mini ? 6 : 8} />
          {b.n.ctx && pctOf(b.n.ctx) !== null && <rect className={cx('ctxbar', heat(pctOf(b.n.ctx)))} x={mini ? 0 : 6} y={BOX_H - (mini ? 6 : 1.5)} width={Math.max(2, ((BOX_W - (mini ? 0 : 12)) * pctOf(b.n.ctx)!) / 100)} height={mini ? 6 : 3} rx={1.5} />}
          {!mini && (
            <>
              <circle className="dot" cx={12} cy={BOX_H / 2} r={4} />
              <text className="t1" x={22} y={13}>{clip(b.n.label, 26)}</text>
              <text className="t2" x={22} y={25}>{clip([b.n.role, LEVEL_WORD[b.n.level], b.n.ctx && [sizeWords(b.n.ctx), b.n.ctx.compactions ? `${b.n.ctx.compactions}×` : ''].filter(Boolean).join(' '), b.n.machine].filter(Boolean).join(' · '), b.n.ctx ? 31 : 34)}</text>
            </>
          )}
        </g>
      ))}
    </>
  )
}
const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)

/* ---------- the minimap, at the list's foot ---------- */

function Minimap() {
  const { root, lay, ready } = useLayout()
  if (!ready) return null
  const c = counts(root)
  return (
    <button type="button" className="loopmini" onClick={openMap} aria-label={`The loop: ${countWords(c)}. Open the loop map`}>
      <span className="lmhead"><b>Loop</b><span>{countWords(c)}</span></span>
      <svg viewBox={`-4 -4 ${lay.w + 8} ${lay.h + 8}`} preserveAspectRatio="xMidYMin meet" aria-hidden="true">
        <Drawing lay={lay} mini />
      </svg>
    </button>
  )
}

/* ---------- the map: the whole tree, pan and zoom ---------- */

type View = { k: number; x: number; y: number }

/** the whole tree in sight; where that would be too small to read (a phone), readable from Okeanos, panned for the rest */
function fit(lay: Layout, w: number, h: number): View {
  const k = Math.min(1.2, (w - 48) / lay.w, (h - 48) / lay.h)
  if (k < 0.6) {
    const root = lay.boxes.find((b) => b.n.kind === 'okeanos')
    return { k: 0.6, x: 16, y: h / 2 - ((root?.y ?? 0) + BOX_H / 2) * 0.6 }
  }
  return { k, x: (w - lay.w * k) / 2, y: Math.max(24, (h - lay.h * k) / 2) }
}

function LoopMap({ close }: { close: () => void }) {
  const { root, lay, ready, error: err } = useLayout()
  const box = useRef<HTMLDivElement>(null)
  const [view, setView] = useState<View | null>(null)
  const drag = useRef<{ x: number; y: number; v: View; moved: boolean } | null>(null)
  const size = () => ({ w: box.current?.clientWidth ?? 800, h: box.current?.clientHeight ?? 600 })
  // fit once, when the graph first arrives; later changes leave the view where the person put it (Fit fits again)
  useEffect(() => { if (ready && !view) { const s = size(); setView(fit(lay, s.w, s.h)) } }, [ready])
  const zoom = (f: number, cx?: number, cy?: number) => setView((v) => {
    if (!v) return v
    const s = size(), px = cx ?? s.w / 2, py = cy ?? s.h / 2, k = Math.min(3, Math.max(0.15, v.k * f))
    return { k, x: px - ((px - v.x) * k) / v.k, y: py - ((py - v.y) * k) / v.k }
  })
  useEffect(() => {
    const el = box.current
    if (!el) return
    const wheel = (e: WheelEvent) => {
      e.preventDefault()
      const r = el.getBoundingClientRect()
      zoom(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top)
    }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => el.removeEventListener('wheel', wheel)
  }, [])
  const down = (e: RPointerEvent) => { if (view) drag.current = { x: e.clientX, y: e.clientY, v: view, moved: false } }
  const move = (e: RPointerEvent) => {
    const d = drag.current
    if (!d) return
    const dx = e.clientX - d.x, dy = e.clientY - d.y
    if (!d.moved && Math.hypot(dx, dy) < 4) return
    if (!d.moved) (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
    d.moved = true
    setView({ ...d.v, x: d.v.x + dx, y: d.v.y + dy })
  }
  const up = () => setTimeout(() => (drag.current = null))
  const pick = (x: DagNode) => { if (!drag.current?.moved) goTo(x, close) }
  const c = counts(root)
  return (
    <div className="loopmap">
      <header className="lmtop">
        <div className="lmt"><b>The loop</b><span>{countWords(c)}</span></div>
        <div className="lmlegend" aria-label="Legend">
          {(Object.keys(LEVEL_WORD) as Level[]).map((l) => <span key={l} className={cx('lg', `l-${l}`)}><i />{LEVEL_WORD[l]}</span>)}
          <span className="lg after"><i />Starts after</span>
        </div>
        <IB icon="minus" label="Zoom out" onClick={() => zoom(1 / 1.25)} />
        <IB icon="plus" label="Zoom in" onClick={() => zoom(1.25)} />
        <IB icon="expand" label="Fit" onClick={() => { const s = size(); setView(fit(lay, s.w, s.h)) }} />
        <IB icon="x" label="Close the loop map" onClick={close} />
      </header>
      <div className="lmbody" ref={box} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}>
        {err && <p className="lmerr">{err}</p>}
        <svg width="100%" height="100%">
          {view && <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}><Drawing lay={lay} onPick={pick} /></g>}
        </svg>
      </div>
    </div>
  )
}

function openMap() {
  openDialog((close) => <LoopMap close={close} />, { view: true, label: 'The loop map' })
}

export default definePlugin({
  name: 'loop',
  setup(reg) {
    reg.sideFoot.push(Minimap)
    reg.agentMarks.push(AgentMark)
    reg.commands.push({ id: 'loop.open', title: 'Open the loop map', area: 'Go to', icon: 'branch', keys: ['G L'], words: 'dag graph tree minimap okeanos guides agents subagents streams loop', run: openMap })
  },
})
