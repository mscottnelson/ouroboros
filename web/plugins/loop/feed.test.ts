import { expect, test } from 'bun:test'
import { makeFeed } from './feed.ts'

test('a second watcher while a fetch is in flight starts no second poll chain', async () => {
  let calls = 0
  let release: () => void = () => {}
  const timers: (() => void)[] = []
  const feed = makeFeed(async () => { calls++; await new Promise<void>((r) => (release = r)); return { at: 1, nodes: [], edges: [] } }, (f) => { timers.push(f); return 0 })
  const stop1 = feed.watch(() => {})
  const stop2 = feed.watch(() => {})
  expect(calls).toBe(1)
  release()
  await new Promise((r) => setTimeout(r))
  expect(timers.length).toBe(1)
  stop1(); stop2()
  timers.shift()!()
  await new Promise((r) => setTimeout(r))
  expect(calls).toBe(1)
})

test('a failed refresh keeps the last graph and says what went wrong', async () => {
  let n = 0
  const feed = makeFeed(async () => (n++ ? { at: 1, error: 'stale' } : { at: 1, nodes: [{ id: 'okeanos', kind: 'okeanos', scope: 'loop' }], edges: [] }), () => 0)
  const stop = feed.watch(() => {})
  await new Promise((r) => setTimeout(r))
  await feed.poll()
  expect([feed.now().graph?.nodes.length, feed.now().error]).toEqual([1, 'stale'])
  stop()
})
