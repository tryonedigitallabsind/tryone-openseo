import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import type { Issue, Paged, PageRow, StructuredData } from '../api'
import { Badge, Card, Empty, ErrorBox, fmtDate, Loading, Pager, StatusCode, Table, useApi } from '../ui'
import { useAudit } from './Audit'

const COLUMNS: [string, string][] = [['url', 'URL'], ['status', 'Status'], ['title', 'Title'], ['word_count', 'Words'], ['depth', 'Depth'], ['response_ms', 'Time (ms)'], ['score', 'Score']]

export function PageExplorer() {
  const { crawl } = useAudit()
  const [filters, setFilters] = useState({ q: '', status: '', indexable: '', sort: 'url', order: 'asc', page: 1 })
  const change = (patch: Partial<typeof filters>) => setFilters((f) => ({ ...f, page: 1, ...patch }))
  const query = new URLSearchParams(Object.entries(filters).filter(([, v]) => v !== '').map(([k, v]) => [k, String(v)]))
  const { data, error } = useApi<Paged<PageRow>>(`/crawls/${crawl.id}/pages?${query}`)
  const sortBy = (key: string) => change({ sort: key, order: filters.sort === key && filters.order === 'asc' ? 'desc' : 'asc' })
  return (
    <Card>
      <div className="mb-3 grid gap-2 sm:grid-cols-3">
        <input aria-label="Search URL or title" placeholder="Search URL or title" value={filters.q} onChange={(e) => change({ q: e.target.value })} />
        <select aria-label="Status filter" value={filters.status} onChange={(e) => change({ status: e.target.value })}>
          <option value="">All status codes</option>
          {['2xx', '3xx', '4xx', '5xx', 'failed'].map((s) => <option key={s}>{s}</option>)}
        </select>
        <select aria-label="Indexability filter" value={filters.indexable} onChange={(e) => change({ indexable: e.target.value })}>
          <option value="">Indexable and not</option>
          <option value="true">Indexable</option>
          <option value="false">Not indexable</option>
        </select>
      </div>
      <ErrorBox message={error} />
      {!data ? !error && <Loading /> : (
        <>
          <Table head={[...COLUMNS.map(([key, label]) => (
            <button key={key} type="button" className="cursor-pointer font-semibold" onClick={() => sortBy(key)}>
              {label}{filters.sort === key ? (filters.order === 'asc' ? ' ↑' : ' ↓') : ''}
            </button>
          )), 'Indexable']}>
            {data.items.map((p) => (
              <tr key={p.id}>
                <td className="min-w-56"><Link className="text-accent underline" to={`/app/crawls/${crawl.id}/pages/${p.id}`}>{p.url}</Link></td>
                <td><StatusCode code={p.status} /></td>
                <td className="min-w-40">{p.title || '–'}</td>
                <td>{p.word_count}</td><td>{p.depth ?? 'sitemap'}</td><td>{p.response_ms}</td><td>{p.score}</td>
                <td>{p.indexable ? 'Yes' : 'No'}</td>
              </tr>
            ))}
          </Table>
          {!data.items.length && <Empty>No pages match these filters.</Empty>}
          <Pager page={data.page} size={data.page_size} total={data.total} onPage={(page) => change({ page })} />
        </>
      )}
    </Card>
  )
}

interface Detail extends PageRow {
  redirects: { from: string; to: string; status: number }[]
  headers: Record<string, string>
  data: { headings?: [number, string][]; structured?: StructuredData; images?: { src: string; alt: string | null }[]; robots?: string; lang?: string }
  links: { url: string; anchor: string; internal: boolean; nofollow: boolean }[]
  linked_from: string[]
  issues: Issue[]
  fetched_at: string
}

export function PageDetail() {
  const { crawl } = useAudit()
  const { pageId } = useParams()
  const { data: p, error } = useApi<Detail>(`/crawls/${crawl.id}/pages/${pageId}`)
  if (!p) return error ? <ErrorBox message={error} /> : <Loading />
  const facts: [string, string | number][] = [
    ['Final URL', p.final_url], ['Fetched', fmtDate(p.fetched_at)], ['Content type', p.content_type || '–'],
    ['Size', `${(p.size / 1024).toFixed(1)} KB`], ['Response time', `${p.response_ms} ms`], ['Title', p.title || '–'],
    ['Meta description', p.description || '–'], ['H1', p.h1 || '–'], ['Canonical', p.canonical || '–'],
    ['Meta robots', p.data.robots || '–'], ['Language', p.data.lang || '–'], ['Words', p.word_count], ['Images', p.image_count],
    ['Internal / external links', `${p.internal_links} / ${p.external_links}`], ['Indexable', p.indexable ? 'Yes' : 'No'], ['Score', p.score],
  ]
  return (
    <div className="space-y-4">
      <Card title={p.url} actions={<StatusCode code={p.status} />}>
        {p.error && <ErrorBox message={p.error} />}
        {!!p.redirects.length && <p className="mb-2 text-sm break-all">Redirects: {[p.redirects[0].from, ...p.redirects.map((r) => r.to)].join(' → ')}</p>}
        <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
          {facts.map(([k, v]) => <div key={k} className="min-w-0"><dt className="text-muted">{k}</dt><dd className="break-words">{v}</dd></div>)}
        </dl>
      </Card>
      <Card title={`Issues on this page (${p.issues.length})`}>
        {p.issues.length ? (
          <Table head={['Severity', 'Issue', 'Details', 'Suggested fix']}>
            {p.issues.map((i) => <tr key={i.id}><td><Badge tone={i.severity}>{i.severity}</Badge></td><td>{i.title}</td><td>{i.explanation}</td><td>{i.fix}</td></tr>)}
          </Table>
        ) : <Empty>No issues detected.</Empty>}
      </Card>
      <Card title="Heading outline">
        {p.data.headings?.length ? (
          <ul className="text-sm">{p.data.headings.map(([level, text], i) => <li key={i} style={{ paddingLeft: (level - 1) * 16 }}><span className="text-muted">H{level}</span> {text || '(empty)'}</li>)}</ul>
        ) : <Empty>No headings.</Empty>}
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={`Linked from (${p.linked_from.length})`}>
          <ul className="max-h-72 overflow-auto text-sm break-all">{p.linked_from.map((u) => <li key={u}>{u}</li>)}</ul>
        </Card>
        <Card title={`Links on this page (${p.links.length})`}>
          <ul className="max-h-72 overflow-auto text-sm break-all">
            {p.links.map((l, i) => <li key={i} className="mb-1">{l.url} <span className="text-muted">{l.anchor ? `“${l.anchor}”` : '(no text)'}{l.internal ? '' : ' · external'}{l.nofollow ? ' · nofollow' : ''}</span></li>)}
          </ul>
        </Card>
        <Card title="Images">
          <ul className="max-h-72 overflow-auto text-sm break-all">
            {p.data.images?.map((img, i) => <li key={i} className="mb-1">{img.src || '(no src)'} <span className={img.alt === null ? 'text-red-500' : 'text-muted'}>{img.alt === null ? 'no alt' : `alt="${img.alt}"`}</span></li>)}
          </ul>
        </Card>
        <Card title="Response headers">
          <ul className="max-h-72 overflow-auto text-sm break-all">{Object.entries(p.headers).map(([k, v]) => <li key={k}><span className="text-muted">{k}:</span> {v}</li>)}</ul>
        </Card>
      </div>
    </div>
  )
}
