import { Download } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { download, getToken, setToken, type Crawl } from '../api'
import { Button, Card, Empty, ErrorBox, Field, fmtDate, Loading, PageHeader, running, Table, useApi } from '../ui'

export function Reports() {
  const crawls = useApi<Crawl[]>('/crawls?limit=200')
  const history = useApi<{ id: number; crawl_id: number; project: string; format: string; size: number; created_at: string }[]>('/reports')
  const [failure, setFailure] = useState('')
  const done = crawls.data?.filter((c) => !running(c.status) && c.status !== 'failed')
  const save = (id: number, format: string) =>
    download(`/crawls/${id}/report?format=${format}`, `openseo-audit-${id}.${format}`).then(history.reload).catch((e: Error) => setFailure(e.message))
  return (
    <>
      <PageHeader title="Reports" sub="PDF is meant for sharing with a client; CSV and JSON for your own analysis." />
      <ErrorBox message={failure || crawls.error} />
      <Card title="Create a report">
        {!done ? <Loading /> : done.length ? (
          <Table head={['Audit', 'Project', 'Date', 'Download']}>
            {done.map((c) => (
              <tr key={c.id}>
                <td><Link className="text-accent underline" to={`/app/crawls/${c.id}`}>#{c.id}</Link></td>
                <td>{c.project_name}</td><td>{fmtDate(c.finished_at)}</td>
                <td><div className="flex gap-2">{['pdf', 'csv', 'json'].map((f) => <Button key={f} onClick={() => save(c.id, f)}><Download size={14} /> {f.toUpperCase()}</Button>)}</div></td>
              </tr>
            ))}
          </Table>
        ) : <Empty>No finished audits yet.</Empty>}
      </Card>
      <Card title="Recently generated" className="mt-4">
        {history.data?.length ? (
          <Table head={['Project', 'Audit', 'Format', 'Size', 'Created']}>
            {history.data.map((r) => <tr key={r.id}><td>{r.project}</td><td>#{r.crawl_id}</td><td>{r.format.toUpperCase()}</td><td>{(r.size / 1024).toFixed(1)} KB</td><td>{fmtDate(r.created_at)}</td></tr>)}
          </Table>
        ) : <Empty>Nothing generated yet.</Empty>}
      </Card>
    </>
  )
}

export function SettingsPage() {
  const { data, error, reload } = useApi<Record<string, any>>('/settings')
  const [token, setValue] = useState(getToken())
  return (
    <>
      <PageHeader title="Settings" sub="Server limits are set with environment variables; see the documentation." />
      <Card title="API token">
        <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); setToken(token); reload() }}>
          <div className="flex-1">
            <Field label="Token" hint="Only needed if the server sets OPENSEO_API_TOKEN. Kept for this browser tab only.">
              <input type="password" autoComplete="off" value={token} onChange={(e) => setValue(e.target.value)} />
            </Field>
          </div>
          <Button type="submit">Save</Button>
        </form>
      </Card>
      <ErrorBox message={error} />
      <Card title="Server limits" className="mt-4">
        {data ? (
          <Table head={['Setting', 'Value']}>
            {Object.entries(data).filter(([k]) => k !== 'user_agents').map(([k, v]) => <tr key={k}><td>{k.replaceAll('_', ' ')}</td><td>{Array.isArray(v) ? v.join(', ') : String(v)}</td></tr>)}
          </Table>
        ) : !error && <Loading />}
      </Card>
    </>
  )
}
