// OURO-91: agents write references short, in GitHub's own forms, and the chat makes them links. The forms are GitHub's
// autolinked references (owner/repo#123, owner/repo@sha:
// https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/autolinked-references-and-urls)
// and its custom autolinks (a key prefix and a URL template with <num>:
// https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/configuring-autolinks-to-reference-external-resources).
// What a short name or a prefix means is the person's, in their settings file (web.links): none is built in.

/** web.links: the default owner for repo#123, short repo names, and GitHub-style key-prefix autolinks */
export type Links = {
  owner?: string
  repos?: Record<string, string>
  autolinks?: { key_prefix: string; url_template: string; is_alphanumeric?: boolean }[]
}

const GH = 'https://github.com'
const esc = (t: string) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
// a link or a web address already there stays as it is
const KEEP = /(\[[^\]\n]{0,300}\]\([^)\s]{0,2000}\)|https?:\/\/[^\s<>]+)/
const REF = /(?<![\w./#@-])(?:([A-Za-z0-9-]{1,100})\/)?([\w.-]{1,100}?)(?:#(\d+)|@([0-9a-f]{7,40}))\b/g

/** markdown with each reference the config resolves made a link; one it can't resolve is left as written */
export function autolinks(text: string, cfg: Links | null | undefined): string {
  if (!cfg) return text
  const keys = (cfg.autolinks ?? []).filter((a) => a.key_prefix && /^https?:\/\/[^\s]*<num>/.test(a.url_template))
  return text
    .split(KEEP)
    .map((part, i) => {
      if (i % 2) return part
      let out = part.replace(REF, (all, owner: string | undefined, repo: string, num?: string, sha?: string) => {
        const full = owner ? `${owner}/${repo}` : cfg.repos?.[repo] ?? (cfg.owner ? `${cfg.owner}/${repo}` : null)
        if (!full) return all
        return `[${all}](${GH}/${full}/${num ? `issues/${num}` : `commit/${sha}`})`
      })
      for (const a of keys)
        out = out.split(KEEP).map((p, j) => (j % 2 ? p : p.replace(new RegExp(`(?<![\\w\\[/=#-])${esc(a.key_prefix)}(${a.is_alphanumeric ? '[A-Za-z0-9]+' : '\\d+'})\\b(?!\\]\\()`, 'g'),
          (all, num: string) => `[${all}](${a.url_template.replaceAll('<num>', encodeURIComponent(num))})`))).join('')
      return out
    })
    .join('')
}
