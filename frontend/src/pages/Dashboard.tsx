import { Plus } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { Crawl } from '../api'
import { Bars, ScoreHistory, severityBars } from '../charts'
import { Badge, buttonClass, Card, Empty, ErrorBox, fmtDate, Loading, PageHeader, Stat, Table, toneOf, useApi } from '../ui'

interface DashboardData {
  total_projects: number; total_crawls: number; urls: number; healthy_urls: number; warning_urls: number; critical_urls: number
  average_score: number | null; issues_by_severity: Record<string, number>
  projects: { id: number; name: string; crawl_id: number; score: number | null; urls: number; warning_urls: number; critical_urls: number }[]
  history: Crawl[]
}

export const crawlLink = (c: Crawl) => (c.status === 'queued' || c.status === 'running' || c.status === 'failed' ? `/app/crawls/${c.id}/progress` : `/app/crawls/${c.id}`)

export function CrawlTable({ crawls }: { crawls: Crawl[] }) {
  if (!crawls.length) return <Empty>No crawls yet.</Empty>
  return (
    <Table head={['Audit', 'Project', 'Status', 'URLs', 'Score', 'Started']}>
      {crawls.map((c) => (
        <tr key={c.id}>
          <td><Link className="text-accent underline" to={crawlLink(c)}>#{c.id}</Link></td>
          <td>{c.project_name}</td>
          <td><Badge tone={c.status === 'completed' ? 'good' : c.status === 'failed' ? 'critical' : 'warning'}>{c.status}</Badge></td>
          <td>{c.pages_crawled}</td>
          <td>{c.score ?? '–'}</td>
          <td>{fmtDate(c.created_at)}</td>
        </tr>
      ))}
    </Table>
  )
}

export function Dashboard() {
  const { data, error } = useApi<DashboardData>('/dashboard')
  if (!data) return error ? <ErrorBox message={error} /> : <Loading />
  const history = data.history.filter((c) => c.status === 'completed' && c.score != null).reverse().map((c) => ({ name: `#${c.id}`, score: c.score! }))
  return (
    <>
      <PageHeader title="Dashboard" sub="Current figures use the latest completed audit of each project.">
        <Link to="/app/projects/new" className={buttonClass('primary')}><Plus size={16} /> New project</Link>
      </PageHeader>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <Stat label="Projects" value={data.total_projects} />
        <Stat label="URLs crawled" value={data.urls} />
        <Stat label="Average health score" value={data.average_score} tone="text-accent" />
        <Stat label="Healthy URLs" value={data.healthy_urls} tone="text-accent" />
        <Stat label="URLs with warnings" value={data.warning_urls} tone={toneOf('warning')} />
        <Stat label="URLs with critical issues" value={data.critical_urls} tone={toneOf('critical')} />
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="Issue distribution"><Bars label="Issues" data={severityBars(data.issues_by_severity)} /></Card>
        <Card title="Score history (recent audits)"><ScoreHistory data={history} /></Card>
      </div>
      <Card title="Project performance" className="mt-4">
        {data.projects.length ? (
          <Table head={['Project', 'Score', 'URLs', 'Warnings', 'Critical']}>
            {data.projects.map((p) => (
              <tr key={p.id}>
                <td><Link className="text-accent underline" to={`/app/projects/${p.id}`}>{p.name}</Link></td>
                <td>{p.score ?? '–'}</td><td>{p.urls}</td><td>{p.warning_urls}</td><td>{p.critical_urls}</td>
              </tr>
            ))}
          </Table>
        ) : <Empty>Create a project and run a crawl to see results here.</Empty>}
      </Card>
      <Card title="Latest activity" className="mt-4"><CrawlTable crawls={data.history} /></Card>
    </>
  )
}
