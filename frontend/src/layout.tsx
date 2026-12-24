import {
  BookOpen, Braces, FileText, FolderKanban, GitCompare, LayoutDashboard, ListChecks, Map, Menu, Moon, Settings, Sun,
  Table2, Wrench, X,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'

export function ThemeToggle() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains('dark'))
  return (
    <button
      type="button"
      className="rounded-md border border-line p-2 cursor-pointer"
      aria-label={dark ? 'Switch to light theme' : 'Switch to dark theme'}
      onClick={() => {
        document.documentElement.classList.toggle('dark', !dark)
        try { localStorage.setItem('openseo-theme', dark ? 'light' : 'dark') } catch { /* private mode */ }
        setDark(!dark)
      }}
    >
      {dark ? <Sun size={16} /> : <Moon size={16} />}
    </button>
  )
}

export function Logo() {
  return (
    <span className="flex items-center gap-2">
      <img src="/logo.webp" alt="Tryone Digital Labs" className="h-9 w-auto dark:hidden" />
      <img src="/logo-light.webp" alt="Tryone Digital Labs" className="hidden h-9 w-auto dark:block" />
      <span className="border-l border-line pl-2 text-sm font-semibold">OpenSEO</span>
    </span>
  )
}

const NAV = [
  ['/app', 'Dashboard', LayoutDashboard],
  ['/app/projects', 'Projects', FolderKanban],
  ['/app/latest/overview', 'Audit overview', ListChecks],
  ['/app/latest/pages', 'Page explorer', Table2],
  ['/app/latest/issues', 'SEO issues', ListChecks],
  ['/app/latest/technical', 'Technical SEO', Wrench],
  ['/app/latest/sitemap', 'Sitemap', Map],
  ['/app/latest/structured', 'Structured data', Braces],
  ['/app/reports', 'Reports', FileText],
  ['/app/compare', 'Compare audits', GitCompare],
  ['/app/settings', 'Settings', Settings],
  ['/app/docs', 'Documentation', BookOpen],
] as const

export function AppLayout() {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  useEffect(() => setOpen(false), [pathname])
  return (
    <div className="min-h-screen lg:flex">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-10 focus:bg-surface focus:p-2">Skip to content</a>
      <aside className="border-b border-line bg-surface lg:w-60 lg:shrink-0 lg:border-b-0 lg:border-r">
        <div className="flex items-center justify-between gap-2 p-3">
          <Link to="/" aria-label="TRYONE OpenSEO home"><Logo /></Link>
          <div className="flex gap-2">
            <ThemeToggle />
            <button type="button" className="rounded-md border border-line p-2 lg:hidden" aria-label="Menu" aria-expanded={open} onClick={() => setOpen(!open)}>
              {open ? <X size={16} /> : <Menu size={16} />}
            </button>
          </div>
        </div>
        <nav aria-label="Main" className={`${open ? 'block' : 'hidden'} px-2 pb-3 lg:block`}>
          {NAV.map(([to, label, Icon]) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/app'}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md border-l-2 px-3 py-2 text-sm ${isActive ? 'border-lime bg-bg font-semibold' : 'border-transparent text-muted hover:text-ink'}`}
            >
              <Icon size={15} /> {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main id="main" className="min-w-0 flex-1 p-4 sm:p-6"><div className="mx-auto max-w-6xl"><Outlet /></div></main>
    </div>
  )
}
