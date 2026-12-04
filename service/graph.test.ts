import { expect, test } from 'bun:test'
import { loopFeed } from './graph.ts'

function fake() {
  const ran: string[] = []
  let at = 3
  const run = async (cmd: string[]) => {
    const op = cmd[2]
    ran.push(op)
    if (op === 'sync') return { code: 0, stdout: '{"changed": 0}', stderr: '' }
    if (op === 'changes') {
      const since = cmd[3] === '--since' ? Number(cmd[4]) : null
      return { code: 0, stdout: JSON.stringify({ at, changed: since === null || at > since }), stderr: '' }
    }
    return { code: 0, stdout: JSON.stringify({ at, nodes: [{ id: 'okeanos' }], edges: [] }), stderr: '' }
  }
  return { ran, run, bump: () => at++ }
}

test('the feed syncs at most every 5 s and reads the scope only when it changed', async () => {
  const f = fake()
  let t = 0
  const read = loopFeed(f.run, () => t)
  expect(await read()).toMatchObject({ at: 3, nodes: [{ id: 'okeanos' }] })
  expect(f.ran).toEqual(['sync', 'changes', 'graph'])
  t = 1_000
  expect(await read(3)).toEqual({ at: 3 })
  expect(f.ran.slice(3)).toEqual(['changes'])
  f.bump()
  t = 6_000
  expect(await read(3)).toMatchObject({ at: 4, nodes: [{ id: 'okeanos' }] })
  expect(f.ran.slice(4)).toEqual(['sync', 'changes', 'graph'])
})

test('pages asking at once share one refresh', async () => {
  const f = fake()
  const read = loopFeed(f.run, () => 0)
  await Promise.all([read(), read(), read()])
  expect(f.ran).toEqual(['sync', 'changes', 'graph'])
})

test('a graph that does not answer says so', async () => {
  const read = loopFeed(async () => ({ code: 1, stdout: '', stderr: 'boom' }), () => 0)
  expect(await read()).toEqual({ error: 'boom' })
})

test('a graph command that hangs is given up on, and the last graph comes back with the error', async () => {
  let hang = false
  const read = loopFeed(async (cmd) => {
    if (hang) return new Promise(() => {})
    return { code: 0, stdout: JSON.stringify(cmd[2] === 'changes' ? { at: 1, changed: true } : { at: 1, nodes: [], edges: [] }), stderr: '' }
  }, () => 0, 50)
  await read()
  hang = true
  const t = Date.now()
  expect(await read(1)).toMatchObject({ at: 1, error: expect.stringContaining('answer') })
  expect(Date.now() - t).toBeLessThan(1000)
})
