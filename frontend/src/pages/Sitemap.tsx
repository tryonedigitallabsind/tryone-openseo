import { Download, Search } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, download, type StructuredData } from '../api'
import { Badge, Button, Card, Empty, ErrorBox, Loading, Pager, Stat, StatusCode, Table, useApi } from '../ui'
import { useAudit } from './Audit'

interface SitemapView {
  files: { url: string; status: number; error: string; type: string; count: number }[]
  entries: { url: string; sitemap: string; lastmod: string; status: number | null; linked: boolean }[]
  not_discovered: string[]
  missing_from_sitemap: string[]
}

export function Sitemap() {
  const { crawl } = useAudit()
  const { data, error } = useApi<SitemapView>(`/sitemaps?crawl_id=${crawl.id}`)
  const [page, setPage] = useState(1)
  const [failure, setFailure] = useState('')
  if (!data) return error ? <ErrorBox message={error} /> : <Loading />
  const list = (title: string, urls: string[], empty: string) => (
    <Card title={`${title} (${urls.length})`}>
      {urls.length ? <ul className="max-h-72 overflow-auto text-sm break-all">{urls.map((u) => <li key={u}>{u}</li>)}</ul> : <Empty>{empty}</Empty>}
    </Card>
  )
  return (
    <div className="space-y-4">
      <ErrorBox message={failure} />
      <div className="grid grid-cols-3 gap-3">
        <Stat label="URLs in sitemaps" value={data.entries.length} />
        <Stat label="In sitemap, no link path found" value={data.not_discovered.length} />
        <Stat label="Indexable, missing from sitemap" value={data.missing_from_sitemap.length} />
      </div>
      <Card title="Sitemap files">
        {data.files.length ? (
          <Table head={['File', 'Status', 'Type', 'URLs', 'Problem']}>
            {data.files.map((f) => <tr key={f.url}><td>{f.url}</td><td><StatusCode code={f.status} /></td><td>{f.type || '–'}</td><td>{f.count}</td><td>{f.error}</td></tr>)}
          </Table>
        ) : <Empty>No sitemap was requested.</Empty>}
      </Card>
      <Card title="Entries" actions={
        <div className="flex gap-2">
          {['csv', 'json'].map((f) => <Button key={f} onClick={() => download(`/sitemaps/export?crawl_id=${crawl.id}&format=${f}`, `openseo-sitemap-${crawl.id}.${f}`).catch((e: Error) => setFailure(e.message))}><Download size={14} /> {f.toUpperCase()}</Button>)}
        </div>
      }>
        <Table head={['URL', 'Last modified', 'Crawl status', 'Reached by links']}>
          {data.entries.slice((page - 1) * 50, page * 50).map((e) => (
            <tr key={e.url}><td>{e.url}</td><td>{e.lastmod || '–'}</td><td>{e.status === null ? 'not crawled' : <StatusCode code={e.status} />}</td><td>{e.linked ? 'Yes' : 'No'}</td></tr>
          ))}
        </Table>
        <Pager page={page} size={50} total={data.entries.length} onPage={setPage} />
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        {list('In sitemap, not discovered', data.not_discovered, 'Every sitemap URL was reached by links.')}
        {list('Discovered, missing from sitemap', data.missing_from_sitemap, 'Nothing is missing.')}
      </div>
    </div>
  )
}

export function StructuredItems({ data }: { data: StructuredData }) {
  if (!data.items.length && !data.errors.length) return <p className="text-muted">No structured data found.</p>
  return (
    <>
      {data.errors.map((e, i) => <p key={i} className="text-red-500">{e}</p>)}
      {data.items.map((item, i) => (
        <p key={i} className="mt-1">
          <Badge tone="good">{item.format}</Badge> <strong>{item.type}</strong>{' '}
          <span className="text-muted">{item.properties.join(', ') || 'no properties'}</span>
          {!!item.missing.length && <span className="block text-amber-600">Commonly recommended but missing: {item.missing.join(', ')}</span>}
        </p>
      ))}
    </>
  )
}

export function Structured() {
  const { crawl } = useAudit()
  const { data, error } = useApi<(StructuredData & { page_id: number; url: string })[]>(`/crawls/${crawl.id}/structured`)
  const [url, setUrl] = useState(crawl.start_url)
  const [single, setSingle] = useState<StructuredData & { url: string }>()
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  async function check(event: FormEvent) {
    event.preventDefault()
    setBusy(true); setFailure(''); setSingle(undefined)
    try { setSingle(await api('/structured-data', 'POST', { url })) } catch (e) { setFailure((e as Error).message) }
    setBusy(false)
  }
  return (
    <div className="space-y-4">
      <Card title="Check a single URL">
        <form onSubmit={check} className="flex gap-2">
          <input aria-label="Page URL" required value={url} onChange={(e) => setUrl(e.target.value)} />
          <Button type="submit" kind="primary" disabled={busy}><Search size={14} /> Check</Button>
        </form>
        <ErrorBox message={failure} />
        {single && <div className="mt-3 text-sm"><p className="break-all">{single.url}</p><StructuredItems data={single} /></div>}
        <p className="mt-3 text-xs text-muted">This lists what is in the HTML. It is not Google’s official rich results validation.</p>
      </Card>
      <ErrorBox message={error} />
      <Card title="Crawled pages">
        {!data ? <Loading /> : data.map((row) => (
          <details key={row.page_id} className="border-b border-line py-2 text-sm">
            <summary className="cursor-pointer break-all">{row.url} <span className="text-muted">· {row.items.length} item(s){row.errors.length ? `, ${row.errors.length} error(s)` : ''}</span></summary>
            <div className="mt-2"><StructuredItems data={row} /><Link className="text-accent underline" to={`/app/crawls/${crawl.id}/pages/${row.page_id}`}>Open page</Link></div>
          </details>
        ))}
      </Card>
    </div>
  )
}
