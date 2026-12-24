import { Link, Route, Routes } from 'react-router-dom'
import { AppLayout } from './layout'
import { AuditLayout, Latest, Overview, Technical } from './pages/Audit'
import { Compare } from './pages/Compare'
import { Dashboard } from './pages/Dashboard'
import { Docs } from './pages/Docs'
import { PageDetail, PageExplorer } from './pages/Explorer'
import { Issues } from './pages/Issues'
import { Landing } from './pages/Landing'
import { CrawlSettings, Progress } from './pages/Crawl'
import { ProjectDetail, ProjectFormPage, Projects } from './pages/Projects'
import { Reports, SettingsPage } from './pages/Reports'
import { Sitemap, Structured } from './pages/Sitemap'
import { Empty } from './ui'

export function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/app" element={<AppLayout />}>
        <Route index element={<Dashboard />} />
        <Route path="projects" element={<Projects />} />
        <Route path="projects/new" element={<ProjectFormPage />} />
        <Route path="projects/:projectId" element={<ProjectDetail />} />
        <Route path="projects/:projectId/edit" element={<ProjectFormPage />} />
        <Route path="projects/:projectId/crawl" element={<CrawlSettings />} />
        <Route path="crawls/:crawlId/progress" element={<Progress />} />
        <Route path="crawls/:crawlId" element={<AuditLayout />}>
          <Route index element={<Overview />} />
          <Route path="pages" element={<PageExplorer />} />
          <Route path="pages/:pageId" element={<PageDetail />} />
          <Route path="issues" element={<Issues />} />
          <Route path="technical" element={<Technical />} />
          <Route path="sitemap" element={<Sitemap />} />
          <Route path="structured" element={<Structured />} />
        </Route>
        <Route path="latest/:section" element={<Latest />} />
        <Route path="reports" element={<Reports />} />
        <Route path="compare" element={<Compare />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="docs" element={<Docs />} />
      </Route>
      <Route path="*" element={<Empty><p className="mb-2 text-lg">Page not found</p><Link className="text-accent underline" to="/app">Go to the dashboard</Link></Empty>} />
    </Routes>
  )
}
