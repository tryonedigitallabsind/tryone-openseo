import { useState } from 'react'
import { api, type Crawl, type Issue, type Project } from '../api'
import { Badge, Button, Card, Empty, ErrorBox, Field, fmtDate, PageHeader, running, Stat, Table, useApi } from '../ui'

interface Result {
  new: Issue[]; resolved: Issue[]; persistent: Issue[]; not_rechecked: Issue[]; partial: boolean
  urls: { before: number; after: number; added: string[]; removed: string[] }
  status_changes: { url: string; before: number; after: number }[]
  scores: Record<string, { before: number; after: number; change: number }>
}

export function Compare() {
  const projects = useApi<Project[]>('/projects')
  const [projectId, setProjectId] = useState('')
  const crawls = useApi<Crawl[]>(projectId ? `/crawls?project_id=${projectId}` : null)
  const [base, setBase] = useState('')
  const [target, setTarget] = useState('')
  const [result, setResult] = useState<Result>()
  const [error, setError] = useState('')
  const done = (crawls.data ?? []).filter((c) => !running(c.status) && c.status !== 'failed')

  async function run() {
    setError(''); setResult(undefined)
    try { setResult(await api<Result>('/comparisons', 'POST', { base_crawl_id: Number(base), target_crawl_id: Number(target) })) }
    catch (e) { setError((e as Error).message) }
  }
  const pick = (label: string, value: string, set: (v: string) => void) => (
    <Field label={label}>
      <select value={value} onChange={(e) => { set(e.target.value); setResult(undefined) }}>
        <option value="">Choose an audit…</option>
        {done.map((c) => <option key={c.id} value={c.id}>#{c.id} – {fmtDate(c.finished_at)} ({c.pages_crawled} URLs)</option>)}
      </select>
    </Field>
  )
  const issues = (title: string, list: Issue[]) => (
    <Card title={`${title} (${list.length})`}>
      {list.length ? (
        <ul className="max-h-80 space-y-1 overflow-auto text-sm">
          {list.map((i) => <li key={i.fingerprint ?? i.id}><Badge tone={i.severity}>{i.severity}</Badge> {i.title} <span className="block break-all text-muted">{i.url}</span></li>)}
        </ul>
      ) : <Empty>None.</Empty>}
    </Card>
  )
  return (
    <>
      <PageHeader title="Compare audits" sub="Both audits must belong to the same project." />
      <ErrorBox message={error || projects.error || crawls.error} />
      <Card>
        <div className="grid items-end gap-3 md:grid-cols-4">
          <Field label="Project">
            <select value={projectId} onChange={(e) => { setProjectId(e.target.value); setBase(''); setTarget(''); setResult(undefined) }}>
              <option value="">Choose a project…</option>
              {projects.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </Field>
          {pick('Earlier audit', base, setBase)}
          {pick('Later audit', target, setTarget)}
          <Button kind="primary" disabled={!base || !target || base === target} onClick={run}>Compare</Button>
        </div>
      </Card>
      {result && (
        <div className="mt-4 space-y-4">
          {result.partial && <ErrorBox message="One of these audits did not finish, so the comparison is incomplete." />}
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Score" value={result.scores.overall ? `${result.scores.overall.before} → ${result.scores.overall.after}` : 'n/a'} />
            <Stat label="URLs" value={`${result.urls.before} → ${result.urls.after}`} />
            <Stat label="New issues" value={result.new.length} />
            <Stat label="Resolved issues" value={result.resolved.length} tone="text-accent" />
          </div>
          <Card title="Score changes">
            <Table head={['Area', 'Before', 'After', 'Change']}>
              {Object.entries(result.scores).map(([k, s]) => <tr key={k}><td>{k.replaceAll('_', ' ')}</td><td>{s.before}</td><td>{s.after}</td><td>{s.change > 0 ? `+${s.change}` : s.change}</td></tr>)}
            </Table>
          </Card>
          <div className="grid gap-4 lg:grid-cols-2">
            {issues('New', result.new)}
            {issues('Resolved', result.resolved)}
            {issues('Still present', result.persistent)}
            {issues('Not rechecked (URL not crawled again)', result.not_rechecked)}
          </div>
          <Card title={`Status code changes (${result.status_changes.length})`}>
            {result.status_changes.length ? (
              <Table head={['URL', 'Before', 'After']}>{result.status_changes.map((s) => <tr key={s.url}><td>{s.url}</td><td>{s.before}</td><td>{s.after}</td></tr>)}</Table>
            ) : <Empty>None.</Empty>}
          </Card>
        </div>
      )}
    </>
  )
}
