// The loop map: the loop as a layered tree from the knowledge graph (dag.ts), dots at the list's foot like an editor's
// minimap, labelled in a map with pan, zoom and a legend. A click on a node goes there. The graph comes from GET /api/graph
// (service/graph.ts), asked again every few seconds and sent again only when the graph's `changes` moved.
import { useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent } from 'react'
import { definePlugin, getState, go, has, openTask, setUI, useSnap } from '@client/kernel.ts'
import { openDialog } from '@client/overlay.tsx'
import { cx, IB } from '@client/ui.tsx'
import { everything, isEverything } from '@shared/view.ts'
import { openChat } from '../fleet/client.tsx'
import { setScope, useGraph, useScope } from '@client/scoped.ts'
import { fromGraph, toGraph } from '@shared/scope.ts'
import { compactedWords, contextLabel, contextOf, DENSE, dagOf, flat, FULL, layout, LEVEL_WORD, pctOf, sizeWords, targetOf, type AgentContext, type DagNode, type Layout, type Level } from './dag.ts'
import './loop.css'

function useLayout() {
  const { graph: g, error: err } = useGraph()
  const s = useScope()
  const drawn = useMemo(() => { const root = dagOf(g ?? { at: 0, nodes: [], edges: [] }); return { root, lay: layout(root, FULL), mini: layout(root, DENSE) } }, [g])
  const lit = useMemo(() => (s ? litOf(drawn.root, s.ids, s.id) : null), [drawn, s?.ids, s?.id])
  return { ...drawn, lit, ready: !!g, error: err }
}

/** what the scope holds, as drawn: the scope's own node's branch, and every task it holds (shared/scope.ts, the
 *  snapshot's fallback included) with the Guides and streams above it and the subagents under it. Null, nothing dimmed,
 *  at Okeanos or when nothing of the scope is drawn (a task on another machine). */
export function litOf(root: DagNode, ids: Set<string> | null, scope: string): Set<string> | null {
  if (!ids) return null
  const gid = toGraph(scope)
  const sp = scope.startsWith('space:') ? scope.slice(6) : null
  const out = new Set<string>()
  const walk = (n: DagNode, up: string[], on: boolean) => {
    const own = on || (sp ? n.kind === 'guide' && n.g?.space === sp : n.id === gid) || (n.kind === 'task' && !!n.task && ids.has(n.task))
    if (own) for (const id of [...up, n.id]) out.add(id)
    for (const k of n.kids) walk(k, [...up, n.id], own)
  }
  walk(root, [], false)
  return out.size ? out : null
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
  // a stream has no chat of its own: a click narrows the scope to it
  if (n.kind === 'stream') { close?.(); setScope(fromGraph(n.id)); return }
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

/* ---------- the drawing: one SVG for both, the minimap as dots ---------- */

function Drawing({ lay, mini, onPick, lit }: { lay: Layout; mini?: boolean; onPick?: (n: DagNode) => void; lit?: Set<string> | null }) {
  const dim = (id: string) => !!lit && !lit.has(id)
  const { w, h } = lay.m
  return (
    <>
      {!mini && <defs><clipPath id="lmclip"><rect x={4} width={w - 10} height={h} /></clipPath></defs>}
      {lay.bands.map((b) => <rect key={b.n.id} className={cx('band', `l-${b.n.level}`, dim(b.n.id) && 'dim')} x={b.x} y={b.y} width={b.w} height={b.h} rx={mini ? 3 : 10}
        {...(onPick ? { role: 'button', tabIndex: 0, 'aria-label': `${b.n.label}, stream: show its tasks`, onClick: () => onPick(b.n), onKeyDown: (e: React.KeyboardEvent) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onPick(b.n) } } } : {})} />)}
      {lay.links.map((k, i) => {
        if (k.after) {
          if (mini) return null
          const a = k.from.x + w / 2, b = k.to.x + w / 2, y = k.from.y, lift = Math.min(lay.m.row - h - 4, 10 + Math.abs(a - b) / 8) // under the row above
          return <path key={i} className="lk after" d={`M${a} ${y} C${a} ${y - lift} ${b} ${y - lift} ${b} ${y}`} />
        }
        const x1 = k.from.x + w / 2, y1 = k.from.y + h, x2 = k.to.x + w / 2, y2 = k.to.y, my = (y1 + y2) / 2
        return <path key={i} className={cx('lk', `l-${k.to.n.level}`, dim(k.to.n.id) && 'dim')} d={`M${x1} ${y1} C${x1} ${my} ${x2} ${my} ${x2} ${y2}`} />
      })}
      {lay.boxes.map((b) => (
        <g key={b.n.id} className={cx('nd', `k-${b.n.kind}`, `l-${b.n.level}`, dim(b.n.id) && 'dim')} transform={`translate(${b.x} ${b.y})`} data-node={b.n.id}
          {...(onPick && targetOf(b.n) ? { role: 'button', tabIndex: 0, 'aria-label': `${b.n.label}, ${b.n.role}, ${LEVEL_WORD[b.n.level]}${b.n.machine ? ` on ${b.n.machine}` : ''}${b.n.ctx ? `, ${contextLabel(b.n.ctx)}` : ''}`, onClick: () => onPick(b.n), onKeyDown: (e: React.KeyboardEvent) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onPick(b.n) } } } : {})}>
          <rect width={w} height={h} rx={mini ? h / 2 : 8} />
          {/* its context: a bar along the box's foot, a line under the minimap's dot */}
          {b.n.ctx && pctOf(b.n.ctx) !== null && <rect className={cx('ctxbar', heat(pctOf(b.n.ctx)))} x={mini ? 0 : 6} y={mini ? h + 1 : h - 1.5} width={Math.max(mini ? 1 : 2, ((w - (mini ? 0 : 12)) * pctOf(b.n.ctx)!) / 100)} height={mini ? 1.5 : 3} rx={mini ? 0.75 : 1.5} />}
          {!mini && (
            <>
              <circle className="dot" cx={11} cy={h / 2} r={4} />
              <text className="t1" x={21} y={14} clipPath="url(#lmclip)">{clip(b.n.label, 18)}</text>
              {/* its context first, in its role's and machine's place (both stay in its label) */}
              <text className="t2" x={21} y={27} clipPath="url(#lmclip)">{clip((b.n.ctx ? [ctxShort(b.n.ctx), LEVEL_WORD[b.n.level]] : [b.n.role, LEVEL_WORD[b.n.level], b.n.machine]).filter(Boolean).join(' · '), 22)}</text>
            </>
          )}
        </g>
      ))}
    </>
  )
}
const ctxShort = (c: AgentContext) => [sizeWords(c), c.compactions ? `${c.compactions}×` : ''].filter(Boolean).join(' ')
const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)

/* ---------- the minimap, at the list's foot ---------- */

function Minimap() {
  const { root, mini: lay, ready, lit } = useLayout()
  if (!ready) return null
  const c = counts(root)
  const m = 4 // past a band's margin
  return (
    <button type="button" className="loopmini" onClick={openMap} aria-label={`The loop: ${countWords(c)}. Open the loop map`}>
      <span className="lmhead"><b>Loop</b><span>{countWords(c)}</span></span>
      {/* never drawn larger than DENSE's own scale: a wide loop shrinks to the strip's width, never grows taller */}
      <svg viewBox={`${-m} ${-m} ${lay.w + 2 * m} ${lay.h + 2 * m}`} style={{ height: lay.h + 2 * m }} preserveAspectRatio="xMidYMid meet" aria-hidden="true">
        <Drawing lay={lay} mini lit={lit} />
      </svg>
    </button>
  )
}

/* ---------- the map: the whole tree, pan and zoom ---------- */

type View = { k: number; x: number; y: number }

/** the whole tree in sight; where that would be too small to read (a phone, a wide level), readable at full height with
 *  Okeanos in the middle, panned sideways for the rest */
function fit(lay: Layout, w: number, h: number): View {
  const k = Math.min(1.2, (w - 32) / lay.w, (h - 32) / lay.h)
  const y = (k: number) => Math.max(16, (h - lay.h * k) / 2)
  if (k < 0.6) {
    const kk = Math.min(1, (h - 32) / lay.h), root = lay.boxes.find((b) => b.n.kind === 'okeanos')
    return { k: kk, x: w / 2 - ((root?.x ?? 0) + lay.m.w / 2) * kk, y: y(kk) }
  }
  return { k, x: (w - lay.w * k) / 2, y: y(k) }
}

function LoopMap({ close }: { close: () => void }) {
  const { root, lay, ready, error: err, lit } = useLayout()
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
          {view && <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}><Drawing lay={lay} onPick={pick} lit={lit} /></g>}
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
