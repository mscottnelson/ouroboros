// Drafts like Slack's: a pen on the row of a space or task whose box holds something unsent, and a Drafts row under
// Everything that lists them all, newest first; a tap goes there with the cursor in the box.
import type { Snapshot } from '@shared/types.ts'
import { agoShort, taskChat } from '@shared/view.ts'
import { focusBox } from './commands.ts'
import { unsent, type Draft } from './drafts.ts'
import { getState, go, openTask, setUI, useDrafts } from './kernel.ts'
import { openMenu } from './overlay.tsx'
import { Cnt, I, Row } from './ui.tsx'

/** where a box's chat is: a space's chat or a task's (null: no longer here, so it isn't listed) */
export function draftWhere(snap: Snapshot, key: string): { name: string; place: string; task: string | null } | null {
  const p = snap.places.find((x) => x.chat === key)
  if (p) return { name: p.name, place: p.id, task: null }
  const t = snap.tasks.find((x) => taskChat(x) === key)
  return t ? { name: t.name, place: t.place, task: t.id } : null
}

const hasUnsent = (d: Draft | undefined) => !!d && (!!d.t.trim() || !!d.files?.length)

/** the pen on a row (none while that chat is the one open: its box is in front of you) */
export function DraftMark({ chat, open }: { chat: string; open?: boolean }) {
  const has = hasUnsent(useDrafts()[chat])
  if (!has || open) return null
  return (
    <span className="dmk" data-draft="">
      <I n="pen" c="s16" />
      <span className="vh">Draft</span>
    </span>
  )
}

const listed = (snap: Snapshot, all: Record<string, Draft>) => unsent(all).flatMap((d) => {
  const w = draftWhere(snap, d.key)
  return w ? [{ ...d, w }] : []
})

/** go to a draft's chat, the cursor at the end of its words (the box draws a moment after the chat opens) */
export function goDraft(snap: Snapshot, key: string) {
  const w = draftWhere(snap, key)
  if (!w) return
  if (w.task) openTask(w.task)
  else go(w.place)
  setUI({ drawer: false })
  let tries = 0
  const put = () => !focusBox(key) && ++tries < 20 && setTimeout(put, 50)
  requestAnimationFrame(put)
}

function DraftList({ snap, close }: { snap: Snapshot; close: () => void }) {
  const now = Date.now()
  return (
    <div className="drafts" aria-label="Drafts">
      {listed(getState().snap ?? snap, useDrafts()).map(({ key, draft, w }) => (
        <Row
          key={key}
          icon={w.task ? 'tasks' : 'chat'}
          label={w.name}
          sub={draft.t.trim().replace(/\s+/g, ' ').slice(0, 120) || `${draft.files?.length ?? 0} files`}
          value={draft.at ? agoShort(draft.at, now) : ''}
          onClick={() => {
            close()
            goDraft(snap, key)
          }}
        />
      ))}
    </div>
  )
}

/** under Everything: Drafts and how many, while any box holds something unsent */
export function DraftsRow({ snap }: { snap: Snapshot }) {
  const n = listed(snap, useDrafts()).length
  if (!n) return null
  return (
    <div className="rowx" data-drafts="">
      <Row icon="pen" label="Drafts" aria-haspopup="menu" end={<Cnt n={n} />} onClick={(e) => openMenu(e.currentTarget, (close) => <DraftList snap={snap} close={close} />, { label: 'Drafts' })} />
    </div>
  )
}
