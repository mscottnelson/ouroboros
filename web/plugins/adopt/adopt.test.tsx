import { expect, test } from 'bun:test'
import { renderToStaticMarkup } from 'react-dom/server'
import { groupsOf, itemsOf, offerNow, picksOf, type Session } from './groups.ts'
import { AdoptBody } from './modal.tsx'

const s = (session: string, cwd: string, at: number, o: Partial<Session> = {}): Session =>
  ({ agent: 'claude', session, cwd, title: `T ${session}`, said: `said ${session}`, at, space: null, space_name: null, ...o })
const rows = [s('a1', '/w/app', 10, { space: 'sp-app', space_name: 'app' }), s('b1', '/w/web', 30, { agent: 'codex' }), s('a2', '/w/app', 20, { space: 'sp-app', space_name: 'app' })]

test('sessions group by folder, newest folder first and newest first within', () => {
  expect(groupsOf(rows).map((g) => [g.name, g.space, g.rows.map((r) => r.session)])).toEqual([['web', null, ['b1']], ['app', 'sp-app', ['a2', 'a1']]])
})

test('only the picked go, with their title (cut to 30) and space ("" a new one)', () => {
  const p = picksOf(rows)
  expect(itemsOf(rows, p)).toEqual([])
  p.a1 = { on: true, title: '  A much longer title than thirty characters  ', space: 'sp-app' }
  p.b1 = { ...p.b1, on: true }
  expect(itemsOf(rows, p)).toEqual([
    { agent: 'claude', session: 'a1', cwd: '/w/app', title: 'A much longer title than thirt', space: 'sp-app' },
    { agent: 'codex', session: 'b1', cwd: '/w/web', title: 'T b1', space: null },
  ])
})

test('the first-run offer: only with no tasks, not offered before, and something to adopt', () => {
  expect(offerNow(0, { sessions: rows })).toBe(true)
  expect(offerNow(1, { sessions: rows })).toBe(false)
  expect(offerNow(0, { sessions: rows, offered: true })).toBe(false)
  expect(offerNow(0, { sessions: [] })).toBe(false)
  expect(offerNow(0, { sessions: rows, error: 'x' })).toBe(false)
})

test('the modal lists each folder with its sessions, a checkbox each, and Adopt; first run says Not now', () => {
  const html = renderToStaticMarkup(<AdoptBody close={() => {}} firstRun got={{ sessions: rows }} />)
  expect(html).toContain('Adopt sessions')
  expect(html).toContain('/w/web')
  expect(html.match(/type="checkbox"/g)?.length).toBe(5) // 2 folders + 3 sessions
  expect(html).toContain('value="T a2"')
  expect(html).toContain('Codex')
  expect(html).toContain('New space: web')
  expect(html).toContain('Not now')
  expect(renderToStaticMarkup(<AdoptBody close={() => {}} got={{ sessions: [] }} />)).toContain('Nothing to adopt')
  expect(renderToStaticMarkup(<AdoptBody close={() => {}} got={null} />)).toContain('Looking for sessions')
})
