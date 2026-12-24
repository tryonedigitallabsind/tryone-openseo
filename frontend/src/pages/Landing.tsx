import { Code, FileText, Gauge, Globe, Lock, Map, Server, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Logo, ThemeToggle } from '../layout'
import { buttonClass, Card } from '../ui'

// Replace with the repository address once the project is published.
export const GITHUB_URL = 'https://github.com/tryonedigitallabsind/tryone-openseo'

const FEATURES = [
  [Globe, 'Site crawler', 'Follows internal links and sitemaps, respects robots.txt, and records redirects and broken links.'],
  [Gauge, 'On-page and technical audit', 'Titles, descriptions, headings, canonicals, images, headers, structured data and more.'],
  [Map, 'Sitemap explorer', 'Compare what your sitemap lists with what the crawl actually reached.'],
  [FileText, 'Client-ready reports', 'PDF, CSV and JSON exports, plus comparison between two audits.'],
  [Lock, 'Privacy first', 'Results stay in your own database. No analytics, no third-party services, no API keys.'],
  [ShieldCheck, 'Safe crawling', 'Private and local network addresses are blocked, including through redirects and DNS tricks.'],
  [Server, 'Self-hosted', 'Runs on your computer or your own server with SQLite or PostgreSQL.'],
] as const

export function Landing() {
  return (
    <div className="mx-auto max-w-5xl px-4">
      <header className="flex items-center justify-between py-4"><Logo /><ThemeToggle /></header>
      <main>
        <section className="border-b border-line py-14">
          <p className="text-xs font-semibold tracking-widest text-accent">TRYONE OPEN SOURCE INITIATIVE</p>
          <h1 className="mt-3 max-w-2xl text-4xl font-semibold tracking-tight sm:text-5xl">TRYONE OpenSEO</h1>
          <p className="mt-4 max-w-xl text-lg text-muted">
            Open-source website SEO auditing and crawling toolkit. Crawl a site, see what needs fixing, and share a clear report.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link to="/app" className={buttonClass('primary')}>Open the app</Link>
            <Link to="/app/docs" className={buttonClass()}>Read the documentation</Link>
            {GITHUB_URL ? (
              <a className={buttonClass()} href={GITHUB_URL} rel="noreferrer"><Code size={16} /> Source on GitHub</a>
            ) : (
              <span className={`${buttonClass()} cursor-default text-muted`}><Code size={16} /> GitHub link coming soon</span>
            )}
          </div>
        </section>
        <section className="grid gap-4 py-10 sm:grid-cols-2 lg:grid-cols-3" aria-label="Features">
          {FEATURES.map(([Icon, title, text]) => (
            <Card key={title}>
              <Icon size={20} className="text-accent" />
              <h2 className="mt-3 font-semibold">{title}</h2>
              <p className="mt-1 text-sm text-muted">{text}</p>
            </Card>
          ))}
        </section>
        <section className="border-t border-line py-10 text-sm text-muted">
          <h2 className="mb-2 text-lg font-semibold text-ink">Free and open source</h2>
          <p className="max-w-2xl">
            Released under the MIT licence. Scores are calculated from the checks the tool runs; they are not Google scores and do not
            promise any ranking.
          </p>
        </section>
      </main>
      <footer className="flex flex-wrap justify-between gap-2 border-t border-line py-6 text-sm text-muted">
        <span>Build. Share. Empower.</span>
        <a className="underline" href="https://www.tryonedigitallabsind.com/" rel="noreferrer">Tryone Digital Labs</a>
      </footer>
    </div>
  )
}
