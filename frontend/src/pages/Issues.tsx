import { Download } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, download, type Issue, type Paged } from '../api'
import { Badge, Button, Card, Empty, ErrorBox, fmtDate, Loading, Pager, useApi } from '../ui'
import { useAudit } from './Audit'

export function Issues() {
  const { crawl } = useAudit()
  const [params] = useSearchParams()
  const [filters, setFilters] = useState({ severity: '', category: '', code: params.get('code') ?? '', q: '', resolved: '', page: 1 })
  const change = (patch: Partial<typeof filters>) => setFilters((f) => ({ ...f, page: 1, ...patch }))
  const query = new URLSearchParams(Object.entries({ crawl_id: crawl.id, ...filters }).filter(([, v]) => v !== '').map(([k, v]) => [k, String(v)]))
  const { data, error, reload } = useApi<Paged<Issue>>(`/issues?${query}`)
  const types = useApi<{ code: string; title: string }[]>(`/issues/types?crawl_id=${crawl.id}`)
  const [failure, setFailure] = useState('')
  const save = (format: string) => download(`/issues/export?crawl_id=${crawl.id}&format=${format}`, `openseo-issues-${crawl.id}.${format}`).catch((e: Error) => setFailure(e.message))
  return (
    <Card actions={<div className="flex gap-2"><Button onClick={() => save('csv')}><Download size={14} /> CSV</Button><Button onClick={() => save('json')}><Download size={14} /> JSON</Button></div>} title="SEO issues">
      <div className="mb-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
        <input aria-label="Search URL" placeholder="Search URL" value={filters.q} onChange={(e) => change({ q: e.target.value })} />
        <select aria-label="Severity" value={filters.severity} onChange={(e) => change({ severity: e.target.value })}>
          <option value="">All severities</option>
          {['critical', 'warning', 'recommendation', 'info'].map((s) => <option key={s}>{s}</option>)}
        </select>
        <select aria-label="Category" value={filters.category} onChange={(e) => change({ category: e.target.value })}>
          <option value="">All categories</option>
          {['crawlability', 'metadata', 'content', 'links', 'technical'].map((s) => <option key={s}>{s}</option>)}
        </select>
        <select aria-label="Issue type" value={filters.code} onChange={(e) => change({ code: e.target.value })}>
          <option value="">All issue types</option>
          {types.data?.map((t) => <option key={t.code} value={t.code}>{t.title}</option>)}
        </select>
        <select aria-label="Resolved state" value={filters.resolved} onChange={(e) => change({ resolved: e.target.value })}>
          <option value="">Open and resolved</option>
          <option value="false">Open</option>
          <option value="true">Resolved</option>
        </select>
      </div>
      <ErrorBox message={error || failure} />
      {!data ? !error && <Loading /> : (
        <>
          <ul className="space-y-2">{data.items.map((i) => <IssueRow key={i.id} issue={i} onSaved={reload} onError={setFailure} />)}</ul>
          {!data.items.length && <Empty>No issues match these filters.</Empty>}
          <Pager page={data.page} size={data.page_size} total={data.total} onPage={(page) => change({ page })} />
        </>
      )}
    </Card>
  )
}

function IssueRow({ issue, onSaved, onError }: { issue: Issue; onSaved: () => void; onError: (m: string) => void }) {
  const [note, setNote] = useState(issue.note)
  const [resolved, setResolved] = useState(issue.resolved)
  const patch = (body: object) => api(`/issues/${issue.id}`, 'PATCH', body).then(onSaved).catch((e: Error) => { setResolved(issue.resolved); onError(e.message) })
  return (
    <li className={`rounded-md border border-line p-3 text-sm ${resolved ? 'opacity-70' : ''}`}>
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={issue.severity}>{issue.severity}</Badge>
        <span className="font-medium">{issue.title}</span>
        <span className="text-xs text-muted">{issue.category} · {issue.kind}</span>
        <label className="ml-auto flex items-center gap-1.5">
          <input type="checkbox" checked={resolved} onChange={(e) => { setResolved(e.target.checked); patch({ resolved: e.target.checked }) }} /> Resolved
        </label>
      </div>
      <p className="mt-1 break-all">{issue.url}</p>
      <p className="mt-1 text-muted break-words">{issue.explanation}</p>
      <details className="mt-1">
        <summary className="cursor-pointer text-accent">Why it matters, fix and notes{issue.note ? ' (has note)' : ''}</summary>
        <p className="mt-2"><strong>Why:</strong> {issue.why}</p>
        <p><strong>Fix:</strong> {issue.fix}</p>
        <p className="text-xs text-muted">Detected {fmtDate(issue.detected_at)}</p>
        <div className="mt-2 flex gap-2">
          <input aria-label="Note" maxLength={2000} placeholder="Add a note" value={note} onChange={(e) => setNote(e.target.value)} />
          <Button onClick={() => patch({ note })} disabled={note === issue.note}>Save</Button>
        </div>
      </details>
    </li>
  )
}
