import { Download } from 'lucide-react'
import { useState } from 'react'
import { Link, Navigate, NavLink, Outlet, useOutletContext, useParams } from 'react-router-dom'
import { download, type Crawl, type Issue, type Summary } from '../api'
import { Bars, severityBars } from '../charts'
import { Badge, Button, buttonClass, Card, Empty, ErrorBox, fmtDate, Loading, PageHeader, running, Score, Stat, Table, toneOf, useApi } from '../ui'

export const useAudit = () => useOutletContext<Summary>()

/** Sidebar shortcuts open the newest finished audit. */
export function Latest() {
  const { section } = useParams()
  const { data, error } = useApi<Crawl[]>('/crawls?limit=50')
  if (!data) return error ? <ErrorBox message={error} /> : <Loading />
  const latest = data.find((c) => !running(c.status) && c.status !== 'failed')
  if (!latest) return <Empty>No finished audit yet. <Link className="text-accent underline" to="/app/projects">Start from a project.</Link></Empty>
  return <Navigate replace to={`/app/crawls/${latest.id}${section === 'overview' ? '' : `/${section}`}`} />
}

const TABS = [['', 'Overview'], ['pages', 'Pages'], ['issues', 'Issues'], ['technical', 'Technical SEO'], ['sitemap', 'Sitemap'], ['structured', 'Structured data']]

export function AuditLayout() {
  const { crawlId } = useParams()
  const { data, error } = useApi<Summary>(`/crawls/${crawlId}/summary`)
  const [failure, setFailure] = useState('')
  if (!data) return error ? <ErrorBox message={error} /> : <Loading />
  const c = data.crawl
  if (running(c.status) || c.status === 'failed') return <Navigate replace to={`/app/crawls/${c.id}/progress`} />
  return (
    <>
      <PageHeader title={`${c.project_name} – audit #${c.id}`} sub={`${c.start_url} · ${fmtDate(c.finished_at)} · ${c.status}`}>
        {(['pdf', 'csv', 'json'] as const).map((format) => (
          <Button key={format} onClick={() => download(`/crawls/${c.id}/report?format=${format}`, `openseo-audit-${c.id}.${format}`).catch((e: Error) => setFailure(e.message))}>
            <Download size={14} /> {format.toUpperCase()}
          </Button>
        ))}
        <Link className={buttonClass('primary')} to={`/app/projects/${c.project_id}/crawl`}>New crawl</Link>
      </PageHeader>
      <ErrorBox message={failure} />
      {c.status !== 'completed' && <ErrorBox message={`This audit was ${c.status}; results cover only the pages that were reached.`} />}
      <nav aria-label="Audit sections" className="mb-4 flex gap-1 overflow-x-auto border-b border-line">
        {TABS.map(([path, label]) => (
          <NavLink key={label} end={path === ''} to={`/app/crawls/${c.id}${path && `/${path}`}`}
            className={({ isActive }) => `whitespace-nowrap border-b-2 px-3 py-2 text-sm ${isActive ? 'border-lime font-semibold' : 'border-transparent text-muted'}`}>
            {label}
          </NavLink>
        ))}
      </nav>
      <Outlet context={data} />
    </>
  )
}

export function Overview() {
  const { crawl, summary, scores, site } = useAudit()
  const types = useApi<{ code: string; title: string; severity: string; count: number }[]>(`/issues/types?crawl_id=${crawl.id}`)
  const rank: Record<string, number> = { critical: 0, warning: 1, recommendation: 2, info: 3 }
  const top = [...(types.data ?? [])].sort((a, b) => rank[a.severity] - rank[b.severity] || b.count - a.count).slice(0, 10)
  return (
    <>
      {site.limit_reached && <p className="mb-3 text-sm text-muted">The page limit was reached, so part of the site may not be included.</p>}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="URLs checked" value={summary.urls} />
        <Stat label="Healthy URLs" value={summary.healthy_urls} tone="text-accent" />
        <Stat label="With warnings" value={summary.warning_urls} tone={toneOf('warning')} />
        <Stat label="With critical issues" value={summary.critical_urls} tone={toneOf('critical')} />
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title={`Health score: ${scores.overall ?? 'not available'}`}>
          <div className="space-y-3">
            <Score label="Technical SEO" value={scores.technical_seo} />
            <Score label="On-page" value={scores.on_page} />
            <Score label="Crawlability" value={scores.crawlability} />
            <Score label="Metadata" value={scores.metadata} />
            <Score label="Content structure" value={scores.content_structure} />
            <Score label="Link health" value={scores.link_health} />
          </div>
          <p className="mt-3 text-xs text-muted">Calculated from this tool’s checks only. Not a Google score. <Link className="underline" to="/app/docs">How it is calculated</Link></p>
        </Card>
        <Card title="Issues by severity"><Bars label="Issues" data={severityBars(summary.issues_by_severity)} /></Card>
        <Card title="Status codes">
          <Bars label="URLs" data={Object.entries(summary.status_codes).map(([name, value]) => ({ name: name === '0' ? 'failed' : name, value }))} />
        </Card>
        <Card title="Fix these first">
          {top.length ? (
            <Table head={['Issue', 'Severity', 'URLs']}>
              {top.map((t) => (
                <tr key={t.code}>
                  <td><Link className="text-accent underline" to={`/app/crawls/${crawl.id}/issues?code=${t.code}`}>{t.title}</Link></td>
                  <td><Badge tone={t.severity}>{t.severity}</Badge></td>
                  <td>{t.count}</td>
                </tr>
              ))}
            </Table>
          ) : <Empty>No issues detected.</Empty>}
        </Card>
      </div>
    </>
  )
}

export function Technical() {
  const { crawl, summary, scores, site, robots_blocked } = useAudit()
  const issues = useApi<Issue[]>(`/crawls/${crawl.id}/issues`)
  const technical = (issues.data ?? []).filter((i) => ['technical', 'crawlability', 'links'].includes(i.category))
  const groups = Object.values(Object.groupBy(technical, (i) => i.code)) as Issue[][]
  const rank = { critical: 0, warning: 1, recommendation: 2, info: 3 }
  groups.sort((a, b) => rank[a[0].severity] - rank[b[0].severity] || b.length - a.length)
  const variant = (v: any) => (!v ? 'not tested' : v.status === 0 ? 'no response' : v.redirected ? 'redirects' : `answers ${v.status}`)
  return (
    <>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Site checks">
          <Table head={['Check', 'Result']}>
            <tr><td>robots.txt</td><td>{site.robots?.status === 200 ? 'found' : site.robots?.error || `status ${site.robots?.status}`}</td></tr>
            <tr><td>Sitemap files read</td><td>{site.sitemaps?.filter((s: any) => s.type).length ?? 0} ({summary.sitemap_urls} URLs)</td></tr>
            <tr><td>HTTP version of the home page</td><td>{variant(site.http_variant)}</td></tr>
            <tr><td>WWW / non-WWW alternative</td><td>{variant(site.www_variant)}</td></tr>
            <tr><td>Indexable pages</td><td>{summary.indexable} of {summary.html_pages}</td></tr>
            <tr><td>External links checked</td><td>{site.external_checked ?? 0}</td></tr>
          </Table>
        </Card>
        <Card title="Technical scores">
          <div className="space-y-3">
            <Score label="Crawlability" value={scores.crawlability} />
            <Score label="Link health" value={scores.link_health} />
            <Score label="Technical" value={scores.technical} />
          </div>
          {!!robots_blocked.length && (
            <details className="mt-4 text-sm">
              <summary className="cursor-pointer">{robots_blocked.length} URL(s) skipped because of robots.txt</summary>
              <ul className="mt-2 space-y-1 break-all text-muted">{robots_blocked.map((u) => <li key={u}>{u}</li>)}</ul>
            </details>
          )}
        </Card>
      </div>
      <ErrorBox message={issues.error} />
      <div className="mt-4 space-y-2">
        {!issues.data && !issues.error && <Loading />}
        {groups.map((group) => (
          <details key={group[0].code} className="rounded-lg border border-line bg-surface p-3 text-sm">
            <summary className="cursor-pointer">
              <Badge tone={group[0].severity}>{group[0].severity}</Badge> <span className="ml-2 font-medium">{group[0].title}</span>
              <span className="ml-2 text-muted">{group.length} URL(s)</span>
            </summary>
            <p className="mt-2 text-muted">{group[0].why} {group[0].fix}</p>
            <ul className="mt-2 space-y-1 break-all">{group.slice(0, 100).map((i) => <li key={i.id}>{i.url} <span className="text-muted">— {i.explanation}</span></li>)}</ul>
          </details>
        ))}
      </div>
    </>
  )
}
