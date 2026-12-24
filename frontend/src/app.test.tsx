import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from './api'
import { App } from './App'
import { Pager, Score } from './ui'

const respond = (routes: Record<string, unknown>) =>
  vi.fn(async (url: string) => {
    const key = Object.keys(routes).find((k) => url.startsWith(k))
    return new Response(JSON.stringify(key ? routes[key] : { detail: 'Nope' }), { status: key ? 200 : 500 })
  })

const at = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

describe('landing page', () => {
  it('names the product and links to the app', () => {
    at('/')
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('TRYONE OpenSEO')
    expect(screen.getByRole('link', { name: 'Open the app' }).getAttribute('href')).toBe('/app')
  })
})

describe('projects', () => {
  it('shows an empty state from real API data', async () => {
    vi.stubGlobal('fetch', respond({ '/api/projects': [] }))
    at('/app/projects')
    expect(await screen.findByText(/No projects yet/)).toBeTruthy()
  })
  it('shows server errors instead of made-up numbers', async () => {
    vi.stubGlobal('fetch', respond({}))
    at('/app')
    expect((await screen.findByRole('alert')).textContent).toContain('Nope')
  })
  it('sends the form to the API and shows a rejection', async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) => new Response(JSON.stringify({ detail: 'Website URL rejected' }), { status: 422 }))
    vi.stubGlobal('fetch', fetchMock)
    at('/app/projects/new')
    fireEvent.change(screen.getByLabelText('Project name'), { target: { value: 'Site' } })
    fireEvent.change(screen.getByLabelText(/Website URL/), { target: { value: 'http://127.0.0.1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create project' }))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('rejected'))
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/projects')
    expect(JSON.parse(init!.body as string)).toMatchObject({ name: 'Site', config: { respect_robots: true } })
  })
})

describe('components', () => {
  it('pager disables impossible moves', () => {
    const onPage = vi.fn()
    render(<Pager page={1} size={25} total={30} onPage={onPage} />)
    expect((screen.getByLabelText('Previous page') as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(screen.getByLabelText('Next page'))
    expect(onPage).toHaveBeenCalledWith(2)
  })
  it('score says when it is unavailable', () => {
    render(<Score label="Metadata" value={null} />)
    expect(screen.getByText('n/a')).toBeTruthy()
  })
  it('api sends JSON and reports validation details', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ detail: [{ loc: ['body', 'name'], msg: 'required' }] }), { status: 422 })))
    await expect(api('/projects', 'POST', {})).rejects.toThrow('name: required')
  })
})
