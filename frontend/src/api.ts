export type Severity = 'critical' | 'warning' | 'recommendation' | 'info'

export interface CrawlConfig {
  max_pages: number; max_depth: number; timeout: number; delay_ms: number; concurrency: number
  include: string[]; exclude: string[]; user_agent: string; respect_robots: boolean; check_external: boolean
}
export interface Crawl {
  id: number; project_id: number; project_name: string; status: string; start_url: string; created_at: string
  finished_at: string | null; pages_crawled: number; pages_queued: number; current_url: string; error: string; score: number | null
}
export interface Project {
  id: number; name: string; url: string; description: string; prepared_for: string; config: CrawlConfig
  created_at: string; crawl_count: number; last_crawl: Crawl | null
}
export interface Issue {
  id: number; code: string; title: string; severity: Severity; category: string; kind: string; url: string
  explanation: string; why: string; fingerprint?: string; fix: string; detected_at: string; resolved: boolean; note: string
}
export interface PageRow {
  id: number; url: string; final_url: string; status: number; error: string; depth: number | null; source: string
  is_html: boolean; indexable: boolean; score: number; content_type: string; size: number; response_ms: number
  title: string; description: string; h1: string; canonical: string; word_count: number
  internal_links: number; external_links: number; image_count: number
}
export interface StructuredData {
  items: { format: string; type: string; properties: string[]; missing: string[] }[]; errors: string[]
}
export interface Paged<T> { items: T[]; total: number; page: number; page_size: number }
export interface Summary {
  crawl: Crawl
  summary: {
    urls: number; html_pages: number; indexable: number; healthy_urls: number; warning_urls: number; critical_urls: number
    issues_by_severity: Record<Severity, number>; issues_by_category: Record<string, number>
    status_codes: Record<string, number>; sitemap_urls: number
  }
  scores: Record<string, any>
  site: Record<string, any>
  robots_blocked: string[]
}

const TOKEN_KEY = 'openseo-token'
export const getToken = () => { try { return sessionStorage.getItem(TOKEN_KEY) ?? '' } catch { return '' } }
export const setToken = (value: string) => { try { sessionStorage.setItem(TOKEN_KEY, value) } catch { /* private mode */ } }

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

async function request(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<Response> {
  const headers: Record<string, string> = {}
  if (method !== 'GET') headers['Content-Type'] = 'application/json'
  if (getToken()) headers.Authorization = `Bearer ${getToken()}`
  let response: Response
  try {
    response = await fetch(`/api${path}`, { method, headers, signal, body: body === undefined ? undefined : JSON.stringify(body) })
  } catch (error) {
    if ((error as Error).name === 'AbortError') throw error
    throw new ApiError(0, 'Cannot reach the OpenSEO server. Is the backend running?')
  }
  if (!response.ok) {
    let detail: any = response.statusText
    try { detail = (await response.json()).detail ?? detail } catch { /* not JSON */ }
    if (Array.isArray(detail)) detail = detail.map((d) => `${d.loc?.slice(-1)[0]}: ${d.msg}`).join('; ')
    throw new ApiError(response.status, String(detail))
  }
  return response
}

export async function api<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await request(path, method, body ?? (method === 'POST' ? {} : undefined), signal)
  return (response.status === 204 ? undefined : await response.json()) as T
}

/** Downloads through fetch so that the API token is sent. */
export async function download(path: string, filename: string): Promise<void> {
  const blob = await (await request(path)).blob()
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

/** Live crawl progress (Server-Sent Events read with fetch). */
export async function watchCrawl(id: number, onUpdate: (crawl: Crawl) => void, signal: AbortSignal): Promise<void> {
  const reader = (await request(`/crawls/${id}/events`, 'GET', undefined, signal)).body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    buffer += decoder.decode(value, { stream: true })
    const events = buffer.split('\n\n')
    buffer = events.pop() ?? ''
    for (const event of events) if (event.startsWith('data: ')) onUpdate(JSON.parse(event.slice(6)))
  }
}
