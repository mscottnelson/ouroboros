// The loop map: the loop as a tree from the knowledge graph (dag.ts), small at the list's foot like an editor's minimap,
// whole in a map with pan, zoom and a legend. A click on a node goes there. The graph comes from GET /api/graph
// (service/graph.ts), asked again every few seconds and sent again only when the graph's `changes` moved.
import { useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent } from 'react'
import { definePlugin, getState, go, has, openTask, setUI } from '@client/kernel.ts'
import { openDialog } from '@client/overlay.tsx'
import { cx, IB } from '@client/ui.tsx'
import { everything } from '@shared/view.ts'
import { openChat } from '../fleet/client.tsx'
import { BOX_H, BOX_W, dagOf, flat, layout, LEVEL_WORD, targetOf, type DagNode, type Graph, type Layout, type Level } from './dag.ts'
import './loop.css'

/* ---------- the feed: one poll for the page, while anything shows the map ---------- */

const EVERY = 4_000
let graph: Graph | null = null
let error = ''
const listeners = new Set<() => void>()
let timer: ReturnType<typeof setTimeout> | null = null

async function poll() {
  timer = null
  if (typeof document === 'undefined' || document.visibilityState !== 'hidden') {
    try {
      const r = await (await fetch(`api/graph${graph ? `?since=${graph.at}` : ''}`, { headers: { 'x-ouroboros': '1' } })).json()
      if (r.error) error = r.error
      else {
        error = ''
        if (r.nodes) graph = r
      }
    } catch {
      error = "Ouroboros didn't answer."
    }
    for (const l of listeners) l()
  }
  if (listeners.size) timer = setTimeout(poll, EVERY)
}

function useGraph(): { graph: Graph | null; error: string } {
  const [, bump] = useState(0)
  useEffect(() => {
    const l = () => bump((n) => n + 1)
    listeners.add(l)
    if (!timer) void poll()
    return () => void listeners.delete(l)
  }, [])
  return { graph, error }
}

function useLayout() {
  const { graph: g, error: err } = useGraph()
  return { ...useMemo(() => { const root = dagOf(g ?? { at: 0, nodes: [], edges: [] }); return { root, lay: layout(root) } }, [g]), ready: !!g, error: err }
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
          {...(onPick && targetOf(b.n) ? { role: 'button', tabIndex: 0, 'aria-label': `${b.n.label}, ${b.n.role}, ${LEVEL_WORD[b.n.level]}${b.n.machine ? ` on ${b.n.machine}` : ''}`, onClick: () => onPick(b.n), onKeyDown: (e: React.KeyboardEvent) => (e.key === 'Enter' || e.key === ' ') && onPick(b.n) } : {})}>
          <rect width={BOX_W} height={BOX_H} rx={mini ? 6 : 8} />
          {!mini && (
            <>
              <circle className="dot" cx={12} cy={BOX_H / 2} r={4} />
              <text className="t1" x={22} y={13}>{clip(b.n.label, 26)}</text>
              <text className="t2" x={22} y={25}>{clip([b.n.role, LEVEL_WORD[b.n.level], b.n.machine].filter(Boolean).join(' · '), 34)}</text>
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
  const { root, lay, error: err } = useLayout()
  const box = useRef<HTMLDivElement>(null)
  const [view, setView] = useState<View | null>(null)
  const drag = useRef<{ x: number; y: number; v: View; moved: boolean } | null>(null)
  const size = () => ({ w: box.current?.clientWidth ?? 800, h: box.current?.clientHeight ?? 600 })
  const n = lay.boxes.length
  // fit once there is something to fit, and again when the tree grows or shrinks
  useEffect(() => { const s = size(); setView(fit(lay, s.w, s.h)) }, [n])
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
    reg.commands.push({ id: 'loop.open', title: 'Open the loop map', area: 'Go to', icon: 'branch', keys: ['G L'], words: 'dag graph tree minimap okeanos guides agents subagents streams loop', run: openMap })
  },
})
