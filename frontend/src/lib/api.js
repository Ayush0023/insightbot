// Small API client. In development Vite proxies /api to the FastAPI backend on port 8000.
const BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')
export const DEMO = import.meta.env.VITE_DEMO === '1'

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

function messageFrom(body, status) {
  if (!body) return `Request failed (${status})`
  if (typeof body.detail === 'string') return body.detail
  if (Array.isArray(body.detail)) return body.detail.map((d) => `${(d.loc || []).slice(-1)[0]}: ${d.msg}`).join('; ')
  return `Request failed (${status})`
}

// No login: each browser gets a random id, so every visitor only sees their own files and questions.
export function visitorId() {
  let id = localStorage.getItem('ib-visitor')
  if (!id || !/^[A-Za-z0-9_-]{8,64}$/.test(id)) {
    id = (globalThis.crypto?.randomUUID?.() || `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`)
    localStorage.setItem('ib-visitor', id)
  }
  return id
}

export async function request(path, { method = 'GET', body, form } = {}) {
  if (DEMO) {
    const { demoRequest } = await import('../demo/demoServer.js')
    try { return await demoRequest(path, { method, body, form }) } catch (e) { throw new ApiError(e.message, e.status || 400) }
  }
  let res
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      headers: { 'X-Visitor-Id': visitorId(), ...(!form && body ? { 'Content-Type': 'application/json' } : {}) },
      body: form || (body ? JSON.stringify(body) : undefined),
    })
  } catch {
    throw new ApiError('Cannot reach the server. Is the backend running on port 8000?', 0)
  }
  if (res.status === 204) return null
  const data = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(messageFrom(data, res.status), res.status)
  return data
}

export const api = {
  health: () => request('/api/health'),
  llmStatus: () => request('/api/llm/status'),
  llmTest: () => request('/api/llm/test', { method: 'POST' }),

  samples: () => request('/api/samples'),
  loadSample: (key) => request(`/api/samples/${key}`, { method: 'POST' }),
  datasets: () => request('/api/datasets'),
  dataset: (id) => request(`/api/datasets/${id}`),
  upload: (file) => {
    const form = new FormData()
    form.append('file', file)
    return request('/api/datasets', { method: 'POST', form })
  },
  rename: (id, name) => request(`/api/datasets/${id}`, { method: 'PATCH', body: { name } }),
  removeDataset: (id) => request(`/api/datasets/${id}`, { method: 'DELETE' }),
  preview: (id, table, limit = 50, offset = 0) =>
    request(`/api/datasets/${id}/preview?${new URLSearchParams({ table, limit, offset })}`),

  cells: (id) => request(`/api/datasets/${id}/cells`),
  ask: (datasetId, question, useContext = true) =>
    request('/api/ask', { method: 'POST', body: { dataset_id: datasetId, question, use_context: useContext } }),
  runSql: (datasetId, sql) => request('/api/sql', { method: 'POST', body: { dataset_id: datasetId, sql } }),
  rerun: (cellId) => request(`/api/cells/${cellId}/rerun`, { method: 'POST' }),
  pin: (cellId, pinned) => request(`/api/cells/${cellId}`, { method: 'PATCH', body: { pinned } }),
  removeCell: (cellId) => request(`/api/cells/${cellId}`, { method: 'DELETE' }),
}
