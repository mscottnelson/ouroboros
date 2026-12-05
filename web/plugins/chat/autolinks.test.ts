import { expect, test } from 'bun:test'
import { autolinks, type Links } from './autolinks.ts'

// OURO-91: agents write GitHub's short reference forms; the chat makes them links from the person's web.links.
const cfg: Links = {
  owner: 'acme',
  repos: { site: 'northwind/website' },
  autolinks: [
    { key_prefix: 'TICK-', url_template: 'https://tracker.example.com/browse/TICK-<num>' },
    { key_prefix: 'DOC-', url_template: 'https://docs.example.com/<num>', is_alphanumeric: true },
  ],
}
const gh = 'https://github.com'

test('owner/repo#N, repo#N (the repos map, then the default owner) are issue or pull request links', () => {
  expect(autolinks('see acme/shop#12.', cfg)).toBe(`see [acme/shop#12](${gh}/acme/shop/issues/12).`)
  expect(autolinks('see site#7', cfg)).toBe(`see [site#7](${gh}/northwind/website/issues/7)`)
  expect(autolinks('(shop#3)', cfg)).toBe(`([shop#3](${gh}/acme/shop/issues/3))`)
})

test('owner/repo@sha and repo@sha are commit links', () => {
  expect(autolinks('in acme/shop@a1b2c3d', cfg)).toBe(`in [acme/shop@a1b2c3d](${gh}/acme/shop/commit/a1b2c3d)`)
  expect(autolinks('in site@0123456789abcdef0123456789abcdef01234567', cfg)).toContain(`(${gh}/northwind/website/commit/0123456789abcdef0123456789abcdef01234567)`)
})

test('a key prefix links by its URL template, alphanumeric when it says so', () => {
  expect(autolinks('TICK-1563 is open', cfg)).toBe('[TICK-1563](https://tracker.example.com/browse/TICK-1563) is open')
  expect(autolinks('DOC-ab12', cfg)).toBe('[DOC-ab12](https://docs.example.com/ab12)')
  expect(autolinks('OTHER-4 and TICK-x', cfg)).toBe('OTHER-4 and TICK-x')
})

test('without a config, or where it is ambiguous, nothing changes; links and words around stay', () => {
  expect(autolinks('shop#3 and TICK-1', {})).toBe('shop#3 and TICK-1')
  expect(autolinks('#12 and a1b2c3d alone', cfg)).toBe('#12 and a1b2c3d alone')
  expect(autolinks('[acme/shop#12](https://x.example) and https://github.com/acme/shop/pull/12', cfg)).toBe('[acme/shop#12](https://x.example) and https://github.com/acme/shop/pull/12')
  expect(autolinks('[Fix](#task=TICK-1) mail a/b#c', cfg)).toBe('[Fix](#task=TICK-1) mail a/b#c')
})
