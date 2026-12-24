import { Play, Square } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, watchCrawl, type Crawl, type CrawlConfig, type Project } from '../api'
import { Badge, Button, buttonClass, Card, ErrorBox, Field, Loading, PageHeader, running, Stat, useApi } from '../ui'

export const DEFAULT_CONFIG: CrawlConfig = {
  max_pages: 100, max_depth: 5, timeout: 15, delay_ms: 500, concurrency: 2, include: [], exclude: [],
  user_agent: 'openseo', respect_robots: true, check_external: true,
}

const lines = (text: string) => text.split('\n').map((l) => l.trim()).filter(Boolean)

export function ConfigFields({ value, onChange }: { value: CrawlConfig; onChange: (v: CrawlConfig) => void }) {
  const set = <K extends keyof CrawlConfig>(key: K, v: CrawlConfig[K]) => onChange({ ...value, [key]: v })
  const [include, setInclude] = useState(value.include.join('\n'))
  const [exclude, setExclude] = useState(value.exclude.join('\n'))
  const num = (key: 'max_pages' | 'max_depth' | 'timeout' | 'delay_ms' | 'concurrency', label: string, min: number, max: number, hint?: string) => (
    <Field label={label} hint={hint}>
      <input type="number" required min={min} max={max} value={value[key]} onChange={(e) => set(key, Number(e.target.value))} />
    </Field>
  )
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {num('max_pages', 'Maximum pages', 1, 100000, 'The server may apply a lower limit.')}
      {num('max_depth', 'Maximum depth', 0, 100, 'Clicks from the start page.')}
      {num('concurrency', 'Concurrent requests', 1, 32)}
      {num('delay_ms', 'Delay between requests (ms)', 0, 60000, 'Be gentle with other people’s servers.')}
      {num('timeout', 'Request timeout (seconds)', 2, 60)}
      <Field label="User-Agent">
        <select value={value.user_agent} onChange={(e) => set('user_agent', e.target.value)}>
          <option value="openseo">TryoneOpenSEO (desktop)</option>
          <option value="openseo-mobile">TryoneOpenSEO (mobile)</option>
        </select>
      </Field>
      <Field label="Include URL patterns" hint="One per line. Use * as a wildcard, e.g. */blog/*">
        <textarea rows={3} value={include} onChange={(e) => { setInclude(e.target.value); set('include', lines(e.target.value)) }} />
      </Field>
      <Field label="Exclude URL patterns" hint="One per line, e.g. */cart*">
        <textarea rows={3} value={exclude} onChange={(e) => { setExclude(e.target.value); set('exclude', lines(e.target.value)) }} />
      </Field>
      <div className="space-y-2 text-sm">
        <label className="flex gap-2"><input type="checkbox" checked={value.respect_robots} onChange={(e) => set('respect_robots', e.target.checked)} /> Respect robots.txt</label>
        {!value.respect_robots && <p className="text-xs text-red-500">Only ignore robots.txt on a website you own or have written permission to audit.</p>}
        <label className="flex gap-2"><input type="checkbox" checked={value.check_external} onChange={(e) => set('check_external', e.target.checked)} /> Check external links (up to 200)</label>
      </div>
    </div>
  )
}

export function CrawlSettings() {
  const { projectId } = useParams()
  const { data, error } = useApi<Project>(`/projects/${projectId}`)
  if (!data) return error ? <ErrorBox message={error} /> : <Loading />
  return <CrawlForm project={data} />
}

function CrawlForm({ project }: { project: Project }) {
  const navigate = useNavigate()
  const [config, setConfig] = useState(project.config)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    try {
      const crawl = await api<Crawl>(`/projects/${project.id}/crawl`, 'POST', config)
      navigate(`/app/crawls/${crawl.id}/progress`)
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }
  return (
    <>
      <PageHeader title="New crawl" sub={`${project.name} · ${project.url}`} />
      <ErrorBox message={error} />
      <form onSubmit={submit} className="space-y-4">
        <Card title="Crawl settings"><ConfigFields value={config} onChange={setConfig} /></Card>
        <Button type="submit" kind="primary" disabled={busy}><Play size={16} /> Start crawl</Button>
      </form>
    </>
  )
}

export function Progress() {
  const { crawlId } = useParams()
  const id = Number(crawlId)
  const [crawl, setCrawl] = useState<Crawl>()
  const [error, setError] = useState('')
  useEffect(() => {
    const abort = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    setCrawl(undefined)
    async function follow() {
      try {
        await watchCrawl(id, (c) => { setCrawl(c); setError('') }, abort.signal)
        // The stream ends when the crawl does; check once more in case the connection dropped early.
        const latest = await api<Crawl>(`/crawls/${id}`, 'GET', undefined, abort.signal)
        setCrawl(latest)
        if (running(latest.status)) timer = setTimeout(follow, 2000)
      } catch (e) {
        if (abort.signal.aborted) return
        setError((e as Error).message)
        if ((e as { status?: number }).status !== 404) timer = setTimeout(follow, 3000)
      }
    }
    follow()
    return () => { abort.abort(); clearTimeout(timer) }
  }, [id])

  if (!crawl) return error ? <ErrorBox message={error} /> : <Loading />
  const active = running(crawl.status)
  return (
    <>
      <PageHeader title={`Audit #${crawl.id} – ${crawl.project_name}`} sub={crawl.start_url}>
        {active && (
          <Button kind="danger" onClick={() => api(`/crawls/${id}/cancel`, 'POST').catch((e: Error) => setError(e.message))}>
            <Square size={14} /> Cancel crawl
          </Button>
        )}
        {!active && crawl.status !== 'failed' && <Link className={buttonClass('primary')} to={`/app/crawls/${id}`}>View results</Link>}
      </PageHeader>
      <ErrorBox message={error || crawl.error} />
      <div aria-live="polite" className="grid grid-cols-3 gap-3">
        <Stat label="Status" value={<Badge tone={crawl.status === 'failed' ? 'critical' : active ? 'warning' : 'good'}>{crawl.status}</Badge>} />
        <Stat label="URLs crawled" value={crawl.pages_crawled} />
        <Stat label="Waiting in queue" value={crawl.pages_queued} />
      </div>
      {active && (
        <Card className="mt-4">
          <div className="h-1 overflow-hidden rounded bg-line"><div className="h-1 w-1/3 animate-pulse rounded bg-lime" /></div>
          <p className="mt-2 text-sm text-muted break-all">{crawl.current_url || 'Reading robots.txt and sitemaps…'}</p>
        </Card>
      )}
    </>
  )
}
