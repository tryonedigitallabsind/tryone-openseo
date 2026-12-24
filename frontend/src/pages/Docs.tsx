import { Card, PageHeader } from '../ui'

const SECTIONS: [string, string[]][] = [
  ['Getting started', [
    'Create a project with the address of a website you are allowed to audit.',
    'Start a crawl. Progress is shown live and you can cancel at any time.',
    'Review the overview, fix the critical issues first, then run a new crawl and compare the two audits.',
  ]],
  ['How the crawler behaves', [
    'It reads robots.txt and obeys it by default, including a crawl delay.',
    'It follows internal links, then visits sitemap URLs that no link led to.',
    'It only sends GET and HEAD requests. It never logs in, submits forms, runs JavaScript or solves CAPTCHAs.',
    'Pages that build their content with JavaScript are audited as their raw HTML.',
  ]],
  ['Health score', [
    'For every check: pass rate = 1 − affected URLs ÷ URLs the check applies to.',
    'Each category is the weighted average of its checks: critical 10, warning 4, recommendation 1. Informational items do not count.',
    'Overall = crawlability 25%, metadata 20%, content 15%, links 20%, technical 20%. On-page combines metadata and content.',
    'A page score starts at 100 and loses 25 per critical issue, 10 per warning and 3 per recommendation.',
    'It measures these checks only. It is not a Google score and does not predict rankings.',
  ]],
  ['Safety and limits', [
    'Local, private, link-local and reserved network addresses are blocked, also after redirects and DNS changes.',
    'Only ports 80 and 443 are allowed unless the server administrator changes it.',
    'Page count, depth, response size, concurrency and simultaneous crawls all have server limits.',
  ]],
]

export function Docs() {
  return (
    <>
      <PageHeader title="Documentation" sub="API reference: /api/docs on your server." />
      <div className="space-y-4">
        {SECTIONS.map(([title, items]) => (
          <Card key={title} title={title}><ul className="list-disc space-y-1 pl-5 text-sm">{items.map((t) => <li key={t}>{t}</li>)}</ul></Card>
        ))}
      </div>
    </>
  )
}
