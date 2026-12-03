import { expect, test } from 'bun:test'
import { renderToStaticMarkup } from 'react-dom/server'
import type { TurnActivity } from '@shared/types.ts'

const store = new Map<string, string>()
;(globalThis as any).localStorage = { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => store.set(k, v), removeItem: (k: string) => store.delete(k) }
const { densityOf, setDensity, toolsOnly, Stream, DensitySwitch } = await import('./stream.tsx')

// The chat's Everything view: a line per thought and step; Messages keeps one folded row per turn.

const turn: TurnActivity = { id: 't1', at: 1, steps: 2, summary: 'Ran a command, asked a helper', rows: [
  { key: 'th1', kind: 'think', text: 'Thought for 4s', steps: ['th1'] },
  { key: 'toolu_1', kind: 'run', text: 'Run the tests: make test', steps: ['toolu_1'], detail: 'make test', at: Date.UTC(2026, 11, 3, 10, 0, 5) },
  { key: 'toolu_2', kind: 'agent', text: 'Asked a helper: Review the diff', steps: ['toolu_2'], helper: 'toolu_2' },
] }

test('Everything on a desktop, Messages on a phone, until one is chosen for that chat; remembered', () => {
  expect(densityOf('t:t1', false)).toBe('everything')
  expect(densityOf('t:t1', true)).toBe('messages')
  setDensity('t:t1', 'messages')
  expect(densityOf('t:t1', false)).toBe('messages')
  expect(JSON.parse(store.get('ouroboros.density')!)).toEqual({ 't:t1': 'messages' })
  expect(densityOf('p:sp1', false)).toBe('everything')
})

test('Messages drops thoughts from a turn, and a turn of only thoughts entirely', () => {
  expect(toolsOnly(turn)!.rows.map((r) => r.kind)).toEqual(['run', 'agent'])
  expect(toolsOnly({ ...turn, rows: [turn.rows[0]!] })).toBeNull()
})

test('Everything draws each thought and step as its own line, in order; a thought with no words does not open', () => {
  const html = renderToStaticMarkup(<Stream a={turn} chat="t:t1" />)
  const lines = [...html.matchAll(/data-step="([^"]+)"/g)].map((m) => m[1])
  expect(lines).toEqual(['th1', 'toolu_1', 'toolu_2'])
  expect(html).toMatch(/<div class="fold quiet step think" data-step="th1">/)
  expect(html).toMatch(/<button type="button" class="fold quiet step" data-step="toolu_1" aria-expanded="false">/)
  expect(html).toContain('Run the tests: make test')
  expect(html).not.toMatch(/\stitle\s*=/)
})

test("a thought whose words the log kept opens to them", () => {
  const html = renderToStaticMarkup(<Stream a={{ ...turn, rows: [{ ...turn.rows[0]!, thought: 'Check the path first.' }] }} chat="t:t1" />)
  expect(html).toContain('<button type="button" class="fold quiet step think" data-step="th1"')
})

test('the switch says which is on', () => {
  setDensity('t:t2', 'everything')
  const html = renderToStaticMarkup(<DensitySwitch chat="t:t2" />)
  expect(html).toContain('role="radiogroup"')
  expect(html).toMatch(/aria-checked="true" class="on">Everything/)
  expect(html).toMatch(/aria-checked="false" class="">Messages|aria-checked="false">Messages/)
})
