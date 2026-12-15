// Demo mode: an in-memory copy of the real API, built from real backend answers on the sample files
// (backend/scripts/build_demo_data.py). Used only when VITE_DEMO=1, for a click-through preview.
import data from './demo-data.json'

const clone = (x) => JSON.parse(JSON.stringify(x))
const NOT_IN_DEMO = 'This preview uses the sample files only. Run InsightBot on your laptop to upload your own file.'
const byId = Object.fromEntries(Object.entries(data.datasets).map(([k, d]) => [d.id, k]))
let seq = 0
const newId = () => `c${Date.now().toString(36)}${(seq++).toString(36)}`

const state = { loaded: ['sales'], cells: { sales: [], students: [], hr: [] } }
data.seed.sales.forEach((c, i) => state.cells.sales.push({ ...clone(c), id: newId(), dataset_id: 'demo-sales', pinned: i === 1, created_at: data.datasets.sales.created_at }))

function fail(message, status = 400) {
  const err = new Error(message)
  err.status = status
  throw err
}

function meta(key) {
  return { ...clone(data.datasets[key]), questions: state.cells[key].length }
}

const words = (s) => new Set(s.toLowerCase().replace(/[^a-z0-9\s]/g, ' ').split(/\s+/).filter((w) => w.length > 2))

function findAnswer(key, question) {
  const answers = data.answers[key]
  const q = question.trim().toLowerCase()
  const exact = Object.keys(answers).find((k) => k.toLowerCase() === q)
  if (exact) return answers[exact]
  const qw = words(question)
  let best = null
  let score = 0
  for (const k of Object.keys(answers)) {
    const kw = words(k)
    const common = [...qw].filter((w) => kw.has(w)).length
    const s = common / Math.max(kw.size, qw.size, 1)
    if (s > score) { score = s; best = k }
  }
  if (best && score >= 0.5) return { ...answers[best], notes: [`Preview: showing the saved answer for “${best}”.`] }
  return null
}

function notSaved(question) {
  return {
    question, status: 'error', mode: 'rules', provider: 'offline', model: '', sql: '', attempts: 0, steps: [],
    result: null, chart: { type: 'none' }, answer: '', report: [], followups: [], assumptions: [], notes: [], ms: 0,
    error: { message: 'This preview only has saved answers for the suggested questions.', hint: 'Try one of the suggestion chips, or run InsightBot on your laptop to ask anything.' },
  }
}

function findCell(id) {
  for (const key of Object.keys(state.cells)) {
    const c = state.cells[key].find((x) => x.id === id)
    if (c) return [key, c]
  }
  return fail('Question not found', 404)
}

async function route(path, method, body) {
  const [p, query] = path.split('?')
  const params = new URLSearchParams(query || '')
  const parts = p.replace(/^\/api\//, '').split('/')

  if (p === '/api/health') return { status: 'ok', app: 'InsightBot (demo)' }
  if (p === '/api/llm/status') return { provider: 'demo', model: 'saved answers', available: false, configured: 'demo', error: null, max_fix_attempts: 2 }
  if (p === '/api/llm/test') return { ok: false, message: 'This is a preview. AI runs when you start InsightBot on your laptop with a free Gemini key.' }
  if (p === '/api/samples') return clone(data.samples)
  if (parts[0] === 'samples' && method === 'POST') {
    const key = parts[1]
    if (!data.datasets[key]) fail('Unknown sample', 404)
    if (!state.loaded.includes(key)) state.loaded.unshift(key)
    return meta(key)
  }
  if (p === '/api/datasets' && method === 'GET') return state.loaded.map(meta)
  if (p === '/api/datasets' && method === 'POST') fail(NOT_IN_DEMO)
  if (parts[0] === 'datasets') {
    const key = byId[parts[1]]
    if (!key || !state.loaded.includes(key)) fail('Dataset not found', 404)
    if (parts.length === 2 && method === 'GET') return meta(key)
    if (parts.length === 2 && method === 'PATCH') { data.datasets[key].name = body.name; return meta(key) }
    if (parts.length === 2 && method === 'DELETE') { state.loaded = state.loaded.filter((k) => k !== key); state.cells[key] = []; return null }
    if (parts[2] === 'cells') return clone(state.cells[key])
    if (parts[2] === 'preview') {
      const table = params.get('table') || data.datasets[key].tables[0].name
      const offset = Number(params.get('offset') || 0)
      const limit = Number(params.get('limit') || 50)
      const res = data.preview[key][table]
      if (!res) fail('Table not found', 404)
      if (offset >= res.rows.length) fail('The preview shows the first 100 rows of each table.')
      const total = data.datasets[key].tables.find((t) => t.name === table).rows
      return { ...clone(res), rows: res.rows.slice(offset, offset + limit), row_count: Math.min(limit, res.rows.length - offset), table, total_rows: total, offset }
    }
  }
  if (p === '/api/ask') {
    const key = byId[body.dataset_id]
    await new Promise((r) => setTimeout(r, 900))
    const found = findAnswer(key, body.question)
    const cell = { ...(found ? clone(found) : notSaved(body.question)), question: body.question, id: newId(), dataset_id: body.dataset_id, pinned: false, created_at: new Date().toISOString() }
    state.cells[key].push(cell)
    return clone(cell)
  }
  if (p === '/api/sql') fail('Custom SQL runs when you start InsightBot on your laptop. This preview only has saved answers.')
  if (parts[0] === 'cells') {
    const [key, cell] = findCell(parts[1])
    if (parts[2] === 'rerun') { await new Promise((r) => setTimeout(r, 600)); return clone(cell) }
    if (method === 'PATCH') { cell.pinned = !!body.pinned; return clone(cell) }
    if (method === 'DELETE') { state.cells[key] = state.cells[key].filter((c) => c.id !== cell.id); return null }
  }
  return fail('Not available in the demo', 404)
}

export async function demoRequest(path, { method = 'GET', body } = {}) {
  await new Promise((r) => setTimeout(r, 120))
  return route(path, method, body)
}
