// End-to-end check against a running server and the test website.
//   python testsite/server.py 8765
//   OPENSEO_ALLOW_PRIVATE_TARGETS=127.0.0.1:8765 uvicorn app.main:app --port 8000
//   node e2e/run.mjs
import { mkdirSync, readFileSync } from 'node:fs'
import { chromium } from 'playwright'

const APP = process.env.APP_URL ?? 'http://127.0.0.1:8000'
const SITE = process.env.SITE_URL ?? 'http://127.0.0.1:8765/'
const SHOTS = process.env.SHOTS_DIR ?? 'e2e/screenshots'
mkdirSync(SHOTS, { recursive: true })

const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || undefined })
const page = await browser.newPage({ viewport: { width: 1360, height: 900 }, acceptDownloads: true })
const errors = []
page.on('pageerror', (e) => errors.push(`page error: ${e.message}`))
page.on('console', (m) => m.type() === 'error' && errors.push(`console: ${m.text()}`))
let passed = 0, failed = 0
async function check(name, fn) {
  try { await fn(); passed++; console.log('ok   ', name) } catch (e) { failed++; console.log('FAIL ', name, '-', e.message.split('\n')[0]) }
}
const expectText = (text) => page.getByText(text).first().waitFor({ timeout: 20000 })
const shot = (name) => page.screenshot({ path: `${SHOTS}/${name}.png` })
const tab = (name) => page.getByRole('navigation', { name: 'Audit sections' }).getByRole('link', { name, exact: true }).click()
const nav = (name) => page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name, exact: true }).click()
const projectName = `E2E ${Date.now()}`

await check('landing page', async () => {
  await page.goto(APP)
  await expectText('TRYONE OPEN SOURCE INITIATIVE')
  await shot('landing')
})
await check('create a project', async () => {
  await page.getByRole('link', { name: 'Open the app' }).click()
  await page.getByRole('link', { name: 'New project' }).click()
  await page.getByLabel('Project name').fill(projectName)
  await page.getByLabel(/Website URL/).fill(SITE)
  await page.getByLabel(/Delay between requests/).fill('200')
  await page.getByRole('button', { name: 'Create project' }).click()
  await page.getByRole('heading', { name: projectName }).waitFor()
})
async function crawl() {
  await page.getByRole('link', { name: 'New crawl' }).first().click()
  await page.getByRole('button', { name: 'Start crawl' }).click()
  await page.getByRole('link', { name: 'View results' }).click({ timeout: 60000 })
  await expectText('Fix these first')
}
await check('run a crawl with live progress and open the results', async () => { await crawl(); await shot('overview') })
const audit = page.url()
await check('page explorer: search and detail', async () => {
  await tab('Pages')
  await page.getByLabel('Search URL or title').fill('services')
  await expectText('1 result')
  await page.getByRole('link', { name: /\/services$/ }).click()
  await expectText('Heading outline')
})
await check('issues: filter, note and resolve persist', async () => {
  await page.goto(`${audit}/issues`)
  await page.getByLabel('Severity').selectOption('critical')
  const first = page.getByRole('listitem').first()
  await first.getByRole('checkbox').check()
  await first.getByText(/Why it matters/).click()
  await first.getByLabel('Note').fill('checked in e2e')
  await first.getByRole('button', { name: 'Save' }).click()
  await expectText('has note')
  await page.reload()
  await page.getByLabel('Resolved state').selectOption('true')
  await expectText('1 result')
  await shot('issues')
})
await check('technical, sitemap and structured data tabs', async () => {
  await tab('Technical SEO'); await expectText('Site checks'); await expectText('Broken internal link'); await shot('technical')
  await tab('Sitemap'); await expectText('Sitemap files'); await expectText('URLs in sitemaps')
  await tab('Structured data'); await expectText('Crawled pages')
  await page.getByLabel('Page URL').fill(`${SITE}schema`)
  await page.getByRole('button', { name: 'Check' }).click()
  await expectText('JSON-LD block could not be parsed')
})
for (const [format, magic] of [['PDF', '%PDF'], ['CSV', 'severity'], ['JSON', '{']]) {
  await check(`download the ${format} report`, async () => {
    await page.goto(audit)
    const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: format }).click()])
    const path = `${SHOTS}/report.${format.toLowerCase()}`
    await download.saveAs(path)
    const head = readFileSync(path, 'utf8').replace(/^\uFEFF/, '').slice(0, 20)
    if (!head.startsWith(magic)) throw new Error(`unexpected file start: ${head}`)
  })
}
await check('second audit and comparison', async () => {
  await page.goto(audit)
  await page.getByRole('link', { name: 'New crawl' }).click()
  await page.getByRole('button', { name: 'Start crawl' }).click()
  await page.getByRole('link', { name: 'View results' }).click({ timeout: 60000 })
  await nav('Compare audits')
  await page.getByLabel('Project').selectOption({ label: projectName })
  const earlier = page.getByLabel('Earlier audit')
  await earlier.locator('option').nth(2).waitFor({ state: 'attached' })
  await earlier.selectOption({ index: 2 })
  await page.getByLabel('Later audit').selectOption({ index: 1 })
  await page.getByRole('button', { name: 'Compare' }).click()
  await expectText('Still present')
  await shot('compare')
})
await check('cancel a running crawl', async () => {
  await nav('Projects')
  await page.getByRole('link', { name: projectName }).click()
  await page.getByRole('link', { name: 'New crawl' }).click()
  await page.getByLabel(/Delay between requests/).fill('3000')
  await page.getByRole('button', { name: 'Start crawl' }).click()
  await page.getByRole('button', { name: 'Cancel crawl' }).click()
  await expectText('cancelled')
})
await check('a private address is refused with a message', async () => {
  await page.goto(`${APP}/app/projects/new`)
  await page.getByLabel('Project name').fill('blocked')
  await page.getByLabel(/Website URL/).fill('http://169.254.169.254/')
  await page.getByRole('button', { name: 'Create project' }).click()
  await expectText('Website URL rejected')
  errors.splice(0, errors.length, ...errors.filter((e) => !e.includes('422')))
})
await check('dashboard, reports, settings, documentation and sidebar shortcuts', async () => {
  await nav('Dashboard'); await expectText('Latest activity'); await shot('dashboard')
  await nav('Reports'); await expectText('Recently generated')
  await nav('Settings'); await expectText('max pages limit')
  await nav('Documentation'); await expectText('How the crawler behaves')
  for (const [name, text] of [['Audit overview', 'Fix these first'], ['Page explorer', 'Indexability'], ['SEO issues', 'SEO issues'], ['Technical SEO', 'Site checks'], ['Sitemap', 'Sitemap files'], ['Structured data', 'Check a single URL']]) {
    await nav(name)
    if (name === 'Page explorer') await page.getByLabel('Indexability filter').waitFor()
    else await expectText(text)
  }
})
await check('light theme and phone width without sideways scrolling', async () => {
  await page.goto(`${APP}/app`)
  await page.getByRole('button', { name: 'Switch to light theme' }).click()
  await shot('dashboard-light')
  await page.setViewportSize({ width: 375, height: 800 })
  for (const url of [APP, `${APP}/app`, `${APP}/app/projects`, audit, `${audit}/pages`, `${audit}/issues`, `${audit}/technical`, `${audit}/sitemap`, `${APP}/app/compare`]) {
    await page.goto(url)
    await page.waitForLoadState('networkidle')
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    if (extra > 1) throw new Error(`${url} overflows by ${extra}px`)
  }
  await page.goto(audit)
  await expectText('Fix these first')
  await shot('mobile-overview')
})
await check('no browser console errors', async () => { if (errors.length) throw new Error(errors.slice(0, 3).join(' | ')) })

await browser.close()
console.log(`\n${passed} passed, ${failed} failed`)
process.exit(failed ? 1 : 0)
