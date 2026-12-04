// What you typed and haven't sent, kept on this device by where it was typed: a chat's message box by its chat key
// (with the files already up and the message it replies to), any other field by `<where>#<field>` (an artifact's note,
// a card's own answer). A reload, an update or a closed tab brings each back where it was.
// The words stay bare text under `ouroboros.drafts`, as older pages kept them, so a page on an older build (a rollback,
// a branch's web app on the same host) still reads and writes them; what came with them (when, the files, the reply)
// is beside it under `ouroboros.drafts.more`, by the same keys. Text with nothing beside it is a draft of no age.
import type { ReplyQuote } from '@shared/types.ts'

export const DRAFTS_KEY = 'ouroboros.drafts'
export const MORE_KEY = 'ouroboros.drafts.more'

export type DraftFile = { name: string; path: string }
export type DraftReply = ReplyQuote & { id: string }
/** t: the words; at: when last changed (0: kept by an older page) */
export type Draft = { t: string; at: number; files?: DraftFile[]; reply?: DraftReply }

/** a field's key: its place, then the field (a chat's own box has none) */
export const fieldKey = (where: string, field: string) => `${where}#${field}`
/** a chat's message box, not another field */
export const isBox = (key: string) => !key.includes('#')

const empty = (d: Draft) => !d.t && !d.files?.length && !d.reply

/** a field's draft (not a message box's) untouched this long is let go: its card or page is long gone */
export const FIELD_DAYS = 14

/** what storage held, as drafts (texts: ouroboros.drafts; more: ouroboros.drafts.more), anything unreadable dropped;
 *  with `now`, a field's draft older than FIELD_DAYS too */
export function readDrafts(texts: unknown, more: unknown = {}, now?: number): Record<string, Draft> {
  const out: Record<string, Draft> = {}
  const t = texts && typeof texts === 'object' ? (texts as Record<string, unknown>) : {}
  const m = more && typeof more === 'object' ? (more as Record<string, unknown>) : {}
  for (const k of new Set([...Object.keys(t), ...Object.keys(m)])) {
    const v = t[k]
    // a whole draft in place of the text: kept so by a build of this change before it was split
    const o = (v && typeof v === 'object' ? v : m[k] && typeof m[k] === 'object' ? m[k] : {}) as Partial<Draft>
    const text = typeof v === 'string' ? v : typeof o.t === 'string' ? o.t : ''
    const d: Draft = { t: text, at: typeof o.at === 'number' ? o.at : 0 }
    const files = Array.isArray(o.files) ? o.files.filter((f) => f && typeof f.name === 'string' && typeof f.path === 'string') : []
    if (files.length) d.files = files.map((f) => ({ name: f.name, path: f.path }))
    if (o.reply && typeof o.reply === 'object' && typeof o.reply.id === 'string') d.reply = o.reply
    if (now !== undefined && !isBox(k) && now - d.at > FIELD_DAYS * 86_400_000) continue
    if (!empty(d)) out[k] = d
  }
  return out
}

/** the two stored maps a set of drafts is kept as */
export function storedDrafts(all: Record<string, Draft>): { texts: Record<string, string>; more: Record<string, Omit<Draft, 't'>> } {
  const texts: Record<string, string> = {}
  const more: Record<string, Omit<Draft, 't'>> = {}
  for (const [k, { t, ...rest }] of Object.entries(all)) {
    if (t) texts[k] = t
    more[k] = rest
  }
  return { texts, more }
}

/** one draft changed: a new map, the empty one taken out */
export function putDraft(all: Record<string, Draft>, key: string, patch: Partial<Omit<Draft, 'at'>>, at: number): Record<string, Draft> {
  const was = all[key] ?? { t: '', at: 0 }
  const d: Draft = { ...was, ...patch, at }
  if (!d.files?.length) delete d.files
  if (!d.reply) delete d.reply
  const next = { ...all }
  if (empty(d)) delete next[key]
  else next[key] = d
  return next
}

/** the message boxes with something unsent in them, newest first (a box with only spaces in it has none) */
export function unsent(all: Record<string, Draft>, pastes: (key: string) => number = () => 0): { key: string; draft: Draft }[] {
  return Object.entries(all)
    .filter(([k, d]) => isBox(k) && (d.t.trim() || d.files?.length || pastes(k) > 0))
    .map(([key, draft]) => ({ key, draft }))
    .sort((a, b) => b.draft.at - a.draft.at)
}

/** the files a box shows from its draft: each one already up */
export const boxFiles = (all: Record<string, Draft>) =>
  Object.fromEntries(Object.entries(all).flatMap(([k, d]) => (d.files?.length ? [[k, d.files.map((f) => ({ ...f }))]] : [])))
export const boxReplies = (all: Record<string, Draft>) =>
  Object.fromEntries(Object.entries(all).flatMap(([k, d]) => (d.reply ? [[k, d.reply]] : [])))
