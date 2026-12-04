// A newer web app after a release (SHEP-337). The page stays open for days (a tab, the installed app), so the
// service says which build it serves (service/webbuild.ts) and a page on another one updates itself: at once when
// nothing would be lost, else a "New version · Update" chip does it on a tap. The draft and the place come back on
// their own (kept on the device, the URL); a mark left before the reload says "Updated to …" once after it, and stops a
// reload that brought the same old page back from trying again and again.

import type { UpdateStatus } from '@shared/types.ts'

/** the version this page was built as: its index.html says (vite.config.ts; none under test) */
export const OWN_VERSION = typeof document === 'undefined' ? '' : (document.querySelector<HTMLMetaElement>('meta[name="ouroboros-version"]')?.content ?? '')

/** on screen and untouched this long counts as idle */
export const IDLE_AFTER = 60_000
/** a reload that brought the same page back: no new try by itself for this long (the chip still works) */
export const RETRY_AFTER = 10 * 60_000

export const MARK_KEY = 'ouroboros.updating'
export type Mark = { from: string; to: string; at: number }

/** what could be lost by reloading now */
export type Now = {
  /** something can't be picked up again (an upload on its way, dictation) */
  holds: number
  /** something you are looking at would move (a chat read back from its newest): only while on screen */
  looking: number
  call: boolean
  /** a dialog, sheet or the settings window is open */
  modal: boolean
  /** words in a field nothing keeps (drafts.ts keeps the rest: a message box, an artifact's note, a card's answer) */
  unkept: boolean
  hidden: boolean
  /** since the person last touched, typed or scrolled */
  idleMs: number
}

/** Reload by itself now? Only with nothing on the way or open, and the page hidden or left alone. */
export function safeNow(n: Now): boolean {
  if (n.holds > 0 || n.call || n.modal || n.unkept) return false
  if (n.hidden) return true
  return n.looking === 0 && n.idleMs >= IDLE_AFTER
}

/** a field's words a reload would lose: not kept (data-kept), and never a password, which is never kept */
export function unkept(fields: { value: string; type: string; kept: boolean }[]): boolean {
  return fields.some((f) => !['checkbox', 'radio', 'file', 'hidden', 'range', 'color', 'button', 'submit'].includes(f.type) && f.value.trim() !== '' && (!f.kept || f.type === 'password'))
}

/** A reload by itself is allowed unless the last one, a short while ago, brought the same build back. */
export function mayRetry(mark: Mark | null, build: string, now: number): boolean {
  return !mark || mark.from !== build || now - mark.at >= RETRY_AFTER
}

/** Right after a page load: did the update take? Then say so once; else keep the mark so it isn't tried again soon. */
export function afterLoad(mark: Mark | null, build: string, version: string, now: number): { said: string | null; keep: Mark | null } {
  if (!mark) return { said: null, keep: null }
  if (mark.from !== build) return { said: version ? `Updated to ${version}` : 'Updated to the newest version', keep: null }
  return { said: null, keep: now - mark.at < RETRY_AFTER ? mark : null }
}

export function readMark(): Mark | null {
  try {
    const m = JSON.parse(localStorage.getItem(MARK_KEY) ?? 'null') as Mark | null
    return m && typeof m.from === 'string' && typeof m.at === 'number' ? m : null
  } catch {
    return null
  }
}

export function writeMark(m: Mark | null) {
  try {
    if (m) localStorage.setItem(MARK_KEY, JSON.stringify(m))
    else localStorage.removeItem(MARK_KEY)
  } catch {
    /* private mode: no line after, and no guard against trying again */
  }
}

/* ---------- what a reload would close, back in the same tab (sessionStorage: this tab only, gone with it) ---------- */

export const RESUME_KEY = 'ouroboros.resume'
/** a page left longer ago than this starts fresh */
export const RESUME_AFTER = 30 * 60_000
/** the screen's own state that is neither kept on the device (ouroboros.ui) nor in the link: folds, the Tasks tab, how
 *  many Done show, an agent's terminal view, the artifacts search, the Changes pane, an artifact in the middle */
export const RESUMED = ['open', 'tab', 'doneShown', 'aterm', 'tterm', 'artq', 'diff', 'artWide'] as const

export function resumeOf(raw: unknown, now: number): Record<string, unknown> {
  if (!raw || typeof raw !== 'object') return {}
  const r = raw as { at?: unknown; ui?: unknown }
  if (typeof r.at !== 'number' || now - r.at > RESUME_AFTER || !r.ui || typeof r.ui !== 'object') return {}
  const ui = r.ui as Record<string, unknown>
  return Object.fromEntries(RESUMED.filter((k) => k in ui).map((k) => [k, ui[k]]))
}

/** taken once, at load */
export function takeResume(now: number): Record<string, unknown> {
  try {
    const raw = sessionStorage.getItem(RESUME_KEY)
    if (raw === null) return {}
    sessionStorage.removeItem(RESUME_KEY)
    return resumeOf(JSON.parse(raw), now)
  } catch {
    return {}
  }
}

/** left as the page goes (a reload, an update, the tab closing) */
export function leaveResume(ui: Record<string, unknown>, now: number) {
  try {
    sessionStorage.setItem(RESUME_KEY, JSON.stringify({ at: now, ui: Object.fromEntries(RESUMED.map((k) => [k, ui[k]])) }))
  } catch {
    /* no storage for this tab: it starts fresh */
  }
}

/* ---------- main landing (main lands live): said once per commit on this device ---------- */

export const LANDED_KEY = 'ouroboros.landed'
/** a landing older than this when the page hears of it isn't news any more */
export const LAND_SAY_FOR = 30 * 60_000

export function landWords(u: UpdateStatus | null, said: string | null, now: number): { text: string; tone: 'ok' | 'error' } | null {
  if (!u || u.to === said || now - u.at > LAND_SAY_FOR) return null
  if (u.state === 'ok') return { text: u.n > 0 ? `Updated: ${u.n} ${u.n === 1 ? 'change' : 'changes'} from main` : 'Updated from main', tone: 'ok' }
  if (u.state === 'failed') return { text: `Main's newest didn't go in: ${u.error ?? 'the install failed'}`, tone: 'error' }
  return null
}
