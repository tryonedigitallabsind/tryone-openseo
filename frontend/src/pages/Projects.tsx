import { Pencil, Play, Plus, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, type Crawl, type CrawlConfig, type Project } from '../api'
import { ScoreHistory } from '../charts'
import { Button, buttonClass, Card, Empty, ErrorBox, Field, fmtDate, Loading, PageHeader, Table, useApi } from '../ui'
import { ConfigFields, DEFAULT_CONFIG } from './Crawl'
import { CrawlTable } from './Dashboard'

export function Projects() {
  const { data, error } = useApi<Project[]>('/projects')
  return (
    <>
      <PageHeader title="Projects" sub="One project per website.">
        <Link to="/app/projects/new" className={buttonClass('primary')}><Plus size={16} /> New project</Link>
      </PageHeader>
      <ErrorBox message={error} />
      {!data ? !error && <Loading /> : (
        <Card>
          {data.length ? (
            <Table head={['Name', 'Website', 'Audits', 'Latest score', 'Last audit']}>
              {data.map((p) => (
                <tr key={p.id}>
                  <td><Link className="text-accent underline" to={`/app/projects/${p.id}`}>{p.name}</Link></td>
                  <td>{p.url}</td><td>{p.crawl_count}</td><td>{p.last_crawl?.score ?? '–'}</td><td>{fmtDate(p.last_crawl?.created_at)}</td>
                </tr>
              ))}
            </Table>
          ) : <Empty>No projects yet. Create one to start auditing.</Empty>}
        </Card>
      )}
    </>
  )
}

export function ProjectFormPage() {
  const { projectId } = useParams()
  const { data, error } = useApi<Project>(projectId ? `/projects/${projectId}` : null)
  if (projectId && !data) return error ? <ErrorBox message={error} /> : <Loading />
  return <ProjectForm key={data?.id ?? 'new'} project={data} />
}

export function ProjectForm({ project }: { project?: Project }) {
  const navigate = useNavigate()
  const [name, setName] = useState(project?.name ?? '')
  const [url, setUrl] = useState(project?.url ?? '')
  const [description, setDescription] = useState(project?.description ?? '')
  const [preparedFor, setPreparedFor] = useState(project?.prepared_for ?? '')
  const [config, setConfig] = useState<CrawlConfig>(project?.config ?? DEFAULT_CONFIG)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const body = { name, url, description, prepared_for: preparedFor, config }
      const saved = await api<Project>(project ? `/projects/${project.id}` : '/projects', project ? 'PATCH' : 'POST', body)
      navigate(`/app/projects/${saved.id}`)
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader title={project ? 'Edit project' : 'Create project'} />
      <ErrorBox message={error} />
      <form onSubmit={submit} className="space-y-4">
        <Card title="Website">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Project name"><input required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label="Website URL" hint="Only public http and https sites you are allowed to audit.">
              <input required value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://example.com" />
            </Field>
            <Field label="Description"><textarea rows={2} maxLength={2000} value={description} onChange={(e) => setDescription(e.target.value)} /></Field>
            <Field label="Report prepared for" hint="Client name shown on the PDF report (optional)."><input maxLength={120} value={preparedFor} onChange={(e) => setPreparedFor(e.target.value)} /></Field>
          </div>
        </Card>
        <Card title="Default crawl preferences"><ConfigFields value={config} onChange={setConfig} /></Card>
        <Button type="submit" kind="primary" disabled={busy}>{project ? 'Save changes' : 'Create project'}</Button>
      </form>
    </>
  )
}

export function ProjectDetail() {
  const { projectId } = useParams()
  const navigate = useNavigate()
  const project = useApi<Project>(`/projects/${projectId}`)
  const crawls = useApi<Crawl[]>(`/crawls?project_id=${projectId}`)
  const [error, setError] = useState('')
  if (!project.data) return project.error ? <ErrorBox message={project.error} /> : <Loading />
  const p = project.data

  async function remove() {
    if (!window.confirm(`Delete "${p.name}" and all its audits? This cannot be undone.`)) return
    try {
      await api(`/projects/${p.id}`, 'DELETE')
      navigate('/app/projects')
    } catch (e) { setError((e as Error).message) }
  }
  async function removeCrawl(id: number) {
    if (!window.confirm(`Delete audit #${id}? This cannot be undone.`)) return
    try { await api(`/crawls/${id}`, 'DELETE'); crawls.reload(); project.reload() } catch (e) { setError((e as Error).message) }
  }

  const history = (crawls.data ?? []).filter((c) => c.score != null).reverse().map((c) => ({ name: `#${c.id}`, score: c.score! }))
  return (
    <>
      <PageHeader title={p.name} sub={p.url}>
        <Link to={`/app/projects/${p.id}/crawl`} className={buttonClass('primary')}><Play size={16} /> New crawl</Link>
        <Link to="/app/compare" className={buttonClass()}>Compare audits</Link>
        <Link to={`/app/projects/${p.id}/edit`} className={buttonClass()}><Pencil size={14} /> Edit</Link>
        <Button kind="danger" onClick={remove}><Trash2 size={14} /> Delete</Button>
      </PageHeader>
      <ErrorBox message={error || crawls.error} />
      {p.description && <p className="mb-4 text-sm text-muted">{p.description}</p>}
      <Card title="Score history"><ScoreHistory data={history} /></Card>
      <Card title="Audits" className="mt-4">
        {crawls.data ? <CrawlTable crawls={crawls.data} /> : <Loading />}
        {!!crawls.data?.length && (
          <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
            <label htmlFor="delete-audit" className="text-muted">Remove an old audit:</label>
            <select id="delete-audit" className="!w-auto" value="" onChange={(e) => e.target.value && removeCrawl(Number(e.target.value))}>
              <option value="">Choose…</option>
              {crawls.data.map((c) => <option key={c.id} value={c.id}>#{c.id} – {fmtDate(c.created_at)}</option>)}
            </select>
          </div>
        )}
      </Card>
    </>
  )
}
