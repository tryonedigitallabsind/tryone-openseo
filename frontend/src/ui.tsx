import { AlertTriangle, ChevronLeft, ChevronRight } from 'lucide-react'
import { useCallback, useEffect, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { api } from './api'

export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(!!path)
  const [version, setVersion] = useState(0)
  const [seen, setSeen] = useState(path)
  if (seen !== path) { setSeen(path); setData(undefined) }
  useEffect(() => {
    if (!path) { setLoading(false); return }
    const abort = new AbortController()
    setLoading(true)
    api<T>(path, 'GET', undefined, abort.signal)
      .then((result) => { setData(result); setError(''); setLoading(false) })
      .catch((e: Error) => { if (e.name !== 'AbortError') { setError(e.message); setLoading(false) } })
    return () => abort.abort()
  }, [path, version])
  return { data, error, loading, reload: useCallback(() => setVersion((v) => v + 1), []) }
}

const buttonStyles = {
  primary: 'bg-lime text-black hover:brightness-95',
  plain: 'border border-line hover:border-accent',
  danger: 'border border-red-500/50 text-red-600 dark:text-red-400 hover:border-red-500',
}
export const buttonClass = (kind: keyof typeof buttonStyles = 'plain') =>
  `inline-flex items-center gap-2 rounded-md px-3.5 py-2 text-sm font-medium disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer ${buttonStyles[kind]}`

export function Button({ kind = 'plain', className = '', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: keyof typeof buttonStyles }) {
  return <button type="button" {...props} className={`${buttonClass(kind)} ${className}`} />
}

export function Card({ title, children, className = '', actions }: { title?: string; children: ReactNode; className?: string; actions?: ReactNode }) {
  return (
    <section className={`rounded-lg border border-line bg-surface p-4 min-w-0 ${className}`}>
      {(title || actions) && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold">{title}</h2>
          {actions}
        </div>
      )}
      {children}
    </section>
  )
}

export function PageHeader({ title, sub, children }: { title: string; sub?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight break-words">{title}</h1>
        {sub && <p className="mt-1 text-sm text-muted break-all">{sub}</p>}
      </div>
      <div className="flex flex-wrap gap-2">{children}</div>
    </header>
  )
}

export const Stat = ({ label, value, tone = '' }: { label: string; value: ReactNode; tone?: string }) => (
  <Card>
    <div className="text-xs text-muted">{label}</div>
    <div className={`mt-1 text-2xl font-semibold tabular-nums ${tone}`}>{value ?? '–'}</div>
  </Card>
)

const tones: Record<string, string> = {
  critical: 'text-red-600 dark:text-red-400', warning: 'text-amber-700 dark:text-amber-400',
  recommendation: 'text-sky-700 dark:text-sky-400', info: 'text-muted', good: 'text-accent',
}
export const toneOf = (key: string) => tones[key] ?? ''
export const Badge = ({ tone, children }: { tone: string; children: ReactNode }) => (
  <span className={`inline-block whitespace-nowrap rounded border border-current/30 px-1.5 py-0.5 text-xs font-medium ${toneOf(tone)}`}>{children}</span>
)
export const statusTone = (code: number) => (code === 0 || code >= 400 ? 'critical' : code >= 300 ? 'warning' : 'good')
export const StatusCode = ({ code }: { code: number }) => <Badge tone={statusTone(code)}>{code || 'failed'}</Badge>

export const Loading = () => <p role="status" className="py-8 text-center text-sm text-muted">Loading…</p>
export const Empty = ({ children }: { children: ReactNode }) => <div className="py-8 text-center text-sm text-muted">{children}</div>
export const ErrorBox = ({ message }: { message: string }) =>
  message ? (
    <div role="alert" className="mb-4 flex gap-2 rounded-md border border-red-500/50 p-3 text-sm">
      <AlertTriangle size={16} className="mt-0.5 shrink-0 text-red-500" />
      <span className="break-words">{message}</span>
    </div>
  ) : null

export function Table({ head, children }: { head: ReactNode[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table>
        <thead><tr>{head.map((h, i) => <th key={i} scope="col">{h}</th>)}</tr></thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}

export function Pager({ page, size, total, onPage }: { page: number; size: number; total: number; onPage: (p: number) => void }) {
  const last = Math.max(1, Math.ceil(total / size))
  return (
    <nav aria-label="Pagination" className="mt-3 flex items-center justify-between text-sm text-muted">
      <span>{total} result{total === 1 ? '' : 's'}</span>
      <span className="flex items-center gap-2">
        <Button aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}><ChevronLeft size={14} /></Button>
        Page {page} of {last}
        <Button aria-label="Next page" disabled={page >= last} onClick={() => onPage(page + 1)}><ChevronRight size={14} /></Button>
      </span>
    </nav>
  )
}

export function Score({ value, label }: { value: number | null | undefined; label: string }) {
  const tone = value == null ? 'text-muted' : value >= 80 ? 'text-accent' : value >= 50 ? toneOf('warning') : toneOf('critical')
  return (
    <div>
      <div className="flex justify-between text-sm">
        <span>{label}</span>
        <span className={`font-semibold tabular-nums ${tone}`}>{value ?? 'n/a'}</span>
      </div>
      <div className="mt-1 h-1.5 rounded bg-line" role="img" aria-label={`${label}: ${value ?? 'not available'} out of 100`}>
        <div className={`h-1.5 rounded bg-current ${tone}`} style={{ width: `${value ?? 0}%` }} />
      </div>
    </div>
  )
}

export const Field = ({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) => (
  <label className="block text-sm">
    <span className="mb-1 block font-medium">{label}</span>
    {children}
    {hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}
  </label>
)

export const fmtDate = (value: string | null | undefined) => (value ? new Date(value).toLocaleString() : '–')
export const running = (status: string) => status === 'queued' || status === 'running'
