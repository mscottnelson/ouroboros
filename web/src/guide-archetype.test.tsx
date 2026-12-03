// A space's Settings › Agents: the Guide archetype picker lists the guide-kind archetypes, marks the space's, and says
// when a change applies.
import { afterAll, expect, test } from 'bun:test'
import { renderToStaticMarkup } from 'react-dom/server'

const had = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
afterAll(() => {
  if (had) Object.defineProperty(globalThis, 'localStorage', had)
  else delete (globalThis as { localStorage?: unknown }).localStorage
})
const disk = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => disk.get(k) ?? null, setItem: (k: string, v: string) => void disk.set(k, v), removeItem: (k: string) => void disk.delete(k) },
})
const { GuideArchetype } = await import('./settings.tsx')

const list = [
  { name: 'guide', about: null, draft: false },
  { name: 'lead', about: 'a Guide runs a stream of related work', draft: false },
  { name: 'yggdrasil', about: 'the root Guide', draft: false },
]
const config = (guides: Record<string, { name: string; own: boolean }>) => ({ guides, guideArchetypes: list }) as any

test("the picker offers each guide archetype, presses the space's and says it applies at the next start", () => {
  const html = renderToStaticMarkup(<GuideArchetype c={config({ sp1: { name: 'lead', own: true } })} place="sp1" />)
  for (const n of ['guide', 'lead', 'yggdrasil']) expect(html).toContain(`>${n}</button>`)
  expect(html).toContain('aria-pressed="true">lead</button>')
  expect(html).toContain('A Guide runs a stream of related work. Applies at the Guide&#x27;s next start.')
  expect(html).toContain('Reset')
})

test('a space on the default says Default, and none shows until the list is read', () => {
  expect(renderToStaticMarkup(<GuideArchetype c={config({ sp1: { name: 'guide', own: false } })} place="sp1" />)).toContain('Default')
  expect(renderToStaticMarkup(<GuideArchetype c={{ guides: { sp1: { name: 'guide', own: false } } } as any} place="sp1" />)).toBe('')
})
