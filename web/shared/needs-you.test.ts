import { expect, test } from 'bun:test'
import { ALERT_FRESH_MS, alertStands, alertWhat, needsYou, taskAlerts, waitingTasks } from './needs-you.ts'
import { needsCount, nowGroups, statusWord, taskLine } from './view.ts'
import type { Snapshot, Task } from './types.ts'

const T0 = 1_000_000_000
const task = (id: string, o: Partial<Task> = {}) => ({ id, name: id, place: 'shop', status: 'work', ...o }) as Task
const alert = (id: string, o: Record<string, unknown> = {}) => ({ id, at: T0, title: `Fix login · Need your yes`, what: 'Need your yes', body: 'code 123456', chat: 'SHOP-1/worker', task: 'SHOP-1', place: 'shop', notify: true, ...o })
const snapOf = (tasks: Task[], alerts: ReturnType<typeof alert>[]) => ({ places: [{ id: 'shop', name: 'shop' }], tasks, needs: [], alerts }) as unknown as Snapshot

test("a task's alert shows its own words, its newest one", () => {
  const s = snapOf([task('SHOP-1')], [alert('a'), alert('b', { at: T0 + 5, what: 'Newer' })])
  const a = taskAlerts(s, T0 + 10).get('SHOP-1')!
  expect(a.id).toBe('b')
  expect(alertWhat(a)).toBe('Newer')
  expect(alertWhat({ title: 'Old · words' })).toBe('Old · words')
})

test('an alert goes after 15 minutes, unless its task still waits on you (#1561)', () => {
  const later = T0 + ALERT_FRESH_MS + 1
  const a = alert('a')
  expect(alertStands(a, snapOf([task('SHOP-1')], [a]), later)).toBe(false)
  // it asked for the code, then waited: the code stays on screen while it waits
  expect(alertStands(a, snapOf([task('SHOP-1', { status: 'need', needsAt: T0 + 2000 })], [a]), later + 60 * 60_000)).toBe(true)
  // a wait that began long after the alert is another wait
  expect(alertStands(a, snapOf([task('SHOP-1', { status: 'need', needsAt: T0 + 2 * ALERT_FRESH_MS })], [a]), T0 + 3 * ALERT_FRESH_MS)).toBe(false)
  // done, or its agent ended: gone
  expect(alertStands(a, snapOf([task('SHOP-1', { status: 'done' })], [a]), T0 + 1)).toBe(false)
  expect(alertStands({ ...a, ended: true }, snapOf([task('SHOP-1')], [a]), T0 + 1)).toBe(false)
})

test('a working task with a standing alert is under Needs you, and counts', () => {
  const s = snapOf([task('SHOP-1'), task('SHOP-2')], [alert('a')])
  const now = Date.now()
  const fresh = snapOf(s.tasks, [alert('a', { at: now })])
  const groups = nowGroups(fresh.tasks, taskAlerts(fresh, now))
  expect(groups.find((g) => g.name === 'Needs you')!.tasks.map((t) => t.id)).toEqual(['SHOP-1'])
  expect(groups.find((g) => g.name === 'Working')!.tasks.map((t) => t.id)).toEqual(['SHOP-2'])
  expect(needsCount(fresh, 'shop')).toBe(1)
  // without it, the same as before
  expect(nowGroups(fresh.tasks).find((g) => g.name === 'Needs you')!.tasks).toEqual([])
})

test('queued questions show under Needs you while their task stays Working', () => {
  const t = task('SHOP-1', { queuedQuestions: 2, report: { msg: 'Needs a repo decision' } })
  const s = snapOf([t], [])
  s.needs = ['Color?', 'Size?'].map((title, i) => ({ id: `q${i}`, chat: 'SHOP-1/worker', place: 'shop', task: t.id, at: T0 + i,
    question: { id: `q${i}`, title, kind: 'Question', to: 'SHOP-1/worker', choices: [], queued: true } }))
  expect(needsCount(s, 'shop')).toBe(2)
  expect(needsYou(s).map((w) => w.need?.question?.title)).toEqual(['Color?', 'Size?'])
  expect(waitingTasks(needsYou(s)).has(t.id)).toBe(false)
  expect(nowGroups(s.tasks).find((g) => g.name === 'Working')?.tasks).toEqual([t])
  expect(statusWord(t).word).toBe('Working')
  expect(taskLine(t)).toBe('Working · 2 questions for you')
  expect(taskLine({ ...t, queuedQuestions: undefined })).toBe('Working')
  expect(taskLine({ ...t, status: 'need' })).toBe('Needs a repo decision')
})

// Needs you counts honestly: each wait says why (a card, a dead agent, or a turn that ended on words to you)
test('each wait says why: asks you, stopped, or your reply', async () => {
  const { waitOf } = await import('./needs-you.ts')
  const { waitGroups } = await import('./view.ts')
  const tasks = [
    task('ASK', { status: 'need', blocked: 'question', at: T0 + 1 }),
    task('CARD', { status: 'need', at: T0 + 2 }),
    task('DEAD', { status: 'need', stopped: { by: 'error', why: 'Its agent is no longer running.' }, at: T0 + 3 }),
    task('CHECKS', { status: 'need', wait: 'attention', at: T0 + 4 }),
    task('SAID', { status: 'need', wait: 'reply', at: T0 + 5 }),
    task('CUT', { status: 'need', wait: 'provider', at: T0 + 8 }),
    task('OLD', { status: 'need', at: T0 + 9 }),
    task('ALERT', { status: 'need', at: T0 + 6 }),
    task('DONE?', { status: 'ready', at: T0 + 7 }),
  ]
  const s = snapOf(tasks, [alert('a', { task: 'ALERT', chat: 'ALERT/worker', at: T0 })])
  const inferred = (id: string) => ({ id: 'attention', chat: `${id}/worker`, place: 'shop', task: id, at: T0, text: 'x', assistantFirst: true as const })
  s.needs = [...['ASK', 'DEAD', 'CHECKS', 'SAID', 'ALERT', 'CUT', 'OLD'].map(inferred),
    { id: 'q1', chat: 'CARD/worker', place: 'shop', task: 'CARD', at: T0, question: { id: 'q1', title: 'Which?', kind: 'Question', to: 'CARD/worker', choices: [] } }] as Snapshot['needs']
  const by = Object.fromEntries(tasks.map((t) => [t.id, waitOf(s, t, T0 + 10)]))
  // failing checks ask you to act; out of provider retries is stopped; a wait of no known kind asks, never a one-tap close
  expect(by).toEqual({ ASK: 'asks', CARD: 'asks', DEAD: 'stopped', CHECKS: 'asks', SAID: 'reply', ALERT: 'asks', 'DONE?': null, CUT: 'stopped', OLD: 'asks' })
  expect(Object.fromEntries(needsYou(s, T0 + 10).map((w) => [w.task, w.wait]))).toEqual({ ASK: 'asks', CARD: 'asks', DEAD: 'stopped', CHECKS: 'asks', SAID: 'reply', ALERT: 'asks', CUT: 'stopped', OLD: 'asks' })
  // the Tasks panel's Needs you, split the same way, asks first, the ones that only want a close last
  const g = waitGroups(nowGroups(tasks, taskAlerts(s, T0 + 10)).find((x) => x.name === 'Needs you')!.tasks, s, T0 + 10)
  expect(g.map((x) => [x.name, x.tasks.map((t) => t.id)])).toEqual([
    ['Asks you', ['ASK', 'CARD', 'CHECKS', 'OLD', 'ALERT']], ['Stopped', ['DEAD', 'CUT']], ['Ready for review', ['DONE?']], ['Your reply', ['SAID']]])
})
