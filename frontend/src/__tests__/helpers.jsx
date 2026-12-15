import { render } from '@testing-library/react'
import { vi } from 'vitest'
import { AppProvider } from '../lib/AppContext'
import App from '../App'
import demo from '../demo/demo-data.json'

// Real backend output saved by scripts/build_demo_data.py, reused as test fixtures.
export const SALES = demo.datasets.sales
export const SAMPLES = demo.samples
export const TREND = { ...demo.seed.sales[1], id: 'c2', dataset_id: SALES.id, pinned: false, created_at: '2026-12-15T10:00:00Z' }
export const FIXED = { ...demo.seed.sales[0], id: 'c1', dataset_id: SALES.id, pinned: false, created_at: '2026-12-15T10:00:00Z' }
export const LLM = { provider: 'offline', model: 'rules', available: true, error: null }

export function mockApi(routes) {
  const fetchMock = vi.fn(async (url, opts = {}) => {
    const path = String(url).split('?')[0]
    const key = `${opts.method || 'GET'} ${path}`
    const hit = routes[key] ?? routes[path]
    if (hit === undefined) return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 })
    const body = typeof hit === 'function' ? hit(opts) : hit
    if (body === null) return new Response(null, { status: 204 })
    return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
  })
  globalThis.fetch = fetchMock
  return fetchMock
}

export function renderApp() {
  return render(<AppProvider><App /></AppProvider>)
}
