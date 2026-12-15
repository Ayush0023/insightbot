import { useCallback, useEffect, useRef, useState } from 'react'
import { Eye, FileUp, Info, UploadCloud } from 'lucide-react'
import { useApp } from './lib/AppContext'
import { api, DEMO } from './lib/api'
import { indian, timeAgo } from './lib/format'
import Cell, { PendingCell } from './components/Cell'
import { Toasts } from './components/Common'
import Composer from './components/Composer'
import Dashboard from './components/Dashboard'
import Header from './components/Header'
import PreviewModal from './components/PreviewModal'
import SettingsModal from './components/SettingsModal'
import Sidebar from './components/Sidebar'
import Welcome from './components/Welcome'

const MAX_MB = 20

export default function App() {
  const { active, activeId, datasets, upsertDataset, patchDataset, toast, loadError } = useApp()
  const [cells, setCells] = useState([])
  const [cellsFor, setCellsFor] = useState(null)
  const [pending, setPending] = useState(null)
  const [view, setView] = useState('notebook')
  const [settings, setSettings] = useState(false)
  const [preview, setPreview] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [sideOpen, setSideOpen] = useState(false)
  const fileRef = useRef(null)
  const endRef = useRef(null)

  useEffect(() => {
    if (!activeId) { setCells([]); setCellsFor(null); return undefined }
    let live = true
    setCellsFor(null)
    api.cells(activeId).then((c) => { if (live) { setCells(c); setCellsFor(activeId) } }).catch((e) => toast(e.message, 'error'))
    return () => { live = false }
  }, [activeId, toast])

  const upload = useCallback(async (files) => {
    const file = files?.[0]
    if (!file) return
    if (!/\.(csv|tsv|txt|xlsx|xlsm)$/i.test(file.name)) {
      toast(file.name.match(/\.xls$/i) ? 'Old .xls files are not supported. Open it in Excel and save as .xlsx or .csv.' : 'Please choose a CSV or Excel (.xlsx) file.', 'error')
      return
    }
    if (file.size > MAX_MB * 1024 * 1024) { toast(`That file is larger than ${MAX_MB} MB.`, 'error'); return }
    setUploading(true)
    try {
      const meta = await api.upload(file)
      upsertDataset(meta)
      setView('notebook')
      toast(`Loaded ${meta.name}: ${indian(meta.tables.reduce((s, t) => s + t.rows, 0))} rows`, 'success')
    } catch (e) { toast(e.message, 'error') } finally { setUploading(false) }
  }, [toast, upsertDataset])

  // Drop a file anywhere on the page.
  useEffect(() => {
    let depth = 0
    const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes('Files')
    const enter = (e) => { if (hasFiles(e)) { depth += 1; setDragging(true) } }
    const leave = () => { depth = Math.max(0, depth - 1); if (!depth) setDragging(false) }
    const over = (e) => { if (hasFiles(e)) e.preventDefault() }
    const drop = (e) => { if (hasFiles(e)) { e.preventDefault(); depth = 0; setDragging(false); upload(e.dataTransfer.files) } }
    window.addEventListener('dragenter', enter)
    window.addEventListener('dragleave', leave)
    window.addEventListener('dragover', over)
    window.addEventListener('drop', drop)
    return () => { window.removeEventListener('dragenter', enter); window.removeEventListener('dragleave', leave); window.removeEventListener('dragover', over); window.removeEventListener('drop', drop) }
  }, [upload])

  const scrollEnd = () => setTimeout(() => endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }), 60)

  const run = async (question, fn, mode) => {
    if (pending || !active) return
    setView('notebook')
    setPending({ question, mode })
    scrollEnd()
    try {
      const cell = await fn()
      setCells((c) => [...c, cell])
      patchDataset(active.id, { questions: (active.questions || 0) + 1 })
      setTimeout(() => document.getElementById(`cell-${cell.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 80)
    } catch (e) {
      toast(e.message, 'error')
    } finally { setPending(null) }
  }
  const ask = (q, ctx = true) => run(q, () => api.ask(active.id, q, ctx), 'ask')
  const sql = (q) => run(q, () => api.runSql(active.id, q), 'sql')
  const change = (cell) => setCells((c) => c.map((x) => (x.id === cell.id ? cell : x)))
  const remove = (id) => { setCells((c) => c.filter((x) => x.id !== id)); patchDataset(active.id, { questions: Math.max(0, (active.questions || 1) - 1) }) }
  const open = (id) => { setView('notebook'); setTimeout(() => document.getElementById(`cell-${id}`)?.scrollIntoView({ behavior: 'smooth' }), 60) }

  const asked = new Set(cells.map((c) => c.question.toLowerCase()))
  const suggestions = (active?.suggestions || []).filter((s) => !asked.has(s.toLowerCase())).slice(0, cells.length ? 3 : 5)
  const rows = active?.tables.reduce((s, t) => s + t.rows, 0) || 0
  const cols = active?.tables.reduce((s, t) => s + t.columns.length, 0) || 0

  return (
    <div className="app">
      <Header view={view} setView={setView} pinnedCount={cells.filter((c) => c.pinned).length}
        onSettings={() => setSettings(true)} onMenu={() => setSideOpen(true)} />
      {DEMO && (
        <div className="demo-bar"><Info size={14} />Preview with saved answers from the sample files. Questions you type match the closest saved one. Run it on your laptop to ask anything.</div>
      )}
      <div className="body">
        {sideOpen && <div className="scrim only-mobile" onClick={() => setSideOpen(false)} />}
        <Sidebar onUpload={() => fileRef.current?.click()} open={sideOpen} onClose={() => setSideOpen(false)} />
        <main className="main">
          {loadError && <div className="error-box"><b>{loadError}</b><span>Start the backend with <code>uvicorn app.main:app --reload</code> in the backend folder, then refresh.</span></div>}
          {datasets && !active && !loadError && <Welcome onPick={upload} uploading={uploading} />}
          {active && view === 'notebook' && (
            <>
              <div className="nb-head">
                <div>
                  <h1>{active.name}</h1>
                  <div className="muted small">{indian(rows)} rows · {cols} columns{active.tables.length > 1 ? ` · ${active.tables.length} tables` : ''} · added {timeAgo(active.created_at)}</div>
                </div>
                <div className="row">
                  <button className="btn sm" onClick={() => setPreview(true)}><Eye size={15} />Preview data</button>
                  <button className="btn sm ghost" onClick={() => fileRef.current?.click()} disabled={uploading}><FileUp size={15} />New file</button>
                </div>
              </div>
              {cellsFor === activeId && cells.length === 0 && !pending && (
                <div className="start-card">
                  <b>Ask your first question</b>
                  <span className="muted">Pick one below or type your own. Hinglish works too.</span>
                </div>
              )}
              {cellsFor !== activeId && <div className="skeleton" style={{ height: 220 }} />}
              {cells.map((c, i) => <Cell key={c.id} cell={c} n={i + 1} onChange={change} onRemove={remove} onAsk={(q) => ask(q)} />)}
              {pending && <PendingCell question={pending.question} n={cells.length + 1} mode={pending.mode} />}
              <div ref={endRef} />
              <Composer n={cells.length + (pending ? 2 : 1)} busy={!!pending} onAsk={ask} onSql={sql} suggestions={suggestions} />
            </>
          )}
          {active && view === 'dashboard' && (
            <>
              <div className="nb-head"><div><h1>Dashboard</h1><div className="muted small">Answers you pinned from {active.name}</div></div></div>
              <Dashboard cells={cells} onChange={change} onOpen={open} />
            </>
          )}
        </main>
      </div>
      <input ref={fileRef} type="file" accept=".csv,.tsv,.txt,.xlsx,.xlsm" hidden onChange={(e) => { upload(e.target.files); e.target.value = '' }} />
      {dragging && <div className="drop-overlay"><UploadCloud size={36} /><b>Drop to upload</b><span>CSV or Excel</span></div>}
      {settings && <SettingsModal onClose={() => setSettings(false)} />}
      {preview && active && <PreviewModal dataset={active} onClose={() => setPreview(false)} />}
      <Toasts />
    </div>
  )
}
