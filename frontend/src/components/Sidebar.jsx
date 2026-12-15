import { useState } from 'react'
import { Calendar, Database, FileSpreadsheet, Hash, Pencil, Plus, ToggleLeft, Trash2, Type } from 'lucide-react'
import { useApp } from '../lib/AppContext'
import { api } from '../lib/api'
import { indian } from '../lib/format'
import { Confirm } from './Common'

const TYPE_ICON = { number: Hash, date: Calendar, text: Type, bool: ToggleLeft }

export function typeLabel(c) {
  if (c.kind === 'number') return /INT/i.test(c.type) ? 'int' : 'decimal'
  if (c.kind === 'date') return /TIMESTAMP/i.test(c.type) ? 'datetime' : 'date'
  if (c.kind === 'bool') return 'yes/no'
  return 'text'
}

export default function Sidebar({ onUpload, open, onClose }) {
  const { datasets, activeId, setActiveId, active, toast, refreshDatasets, patchDataset, composer } = useApp()
  const [editing, setEditing] = useState(null)
  const [name, setName] = useState('')
  const [confirm, setConfirm] = useState(null)

  const saveName = async (d) => {
    const n = name.trim()
    setEditing(null)
    if (!n || n === d.name) return
    try { patchDataset(d.id, (await api.rename(d.id, n))) } catch (e) { toast(e.message, 'error') }
  }

  return (
    <aside className={`sidebar ${open ? 'open' : ''}`}>
      <div className="side-section">
        <div className="side-title">
          <span>Datasets</span>
          <button className="btn xs" onClick={onUpload}><Plus size={14} />Upload</button>
        </div>
        {datasets == null && <div className="skeleton" style={{ height: 56 }} />}
        {datasets?.length === 0 && <p className="side-note">No data yet. Upload a CSV or Excel file, or try a sample.</p>}
        <ul className="ds-list">
          {datasets?.map((d) => {
            const rows = d.tables.reduce((s, t) => s + t.rows, 0)
            return (
              <li key={d.id} className={d.id === activeId ? 'on' : ''}>
                {editing === d.id ? (
                  <input autoFocus className="input sm" value={name} aria-label="Dataset name" onChange={(e) => setName(e.target.value)}
                    onBlur={() => saveName(d)} onKeyDown={(e) => { if (e.key === 'Enter') saveName(d); if (e.key === 'Escape') setEditing(null) }} />
                ) : (
                  <button className="ds-item" onClick={() => { setActiveId(d.id); onClose?.() }}>
                    {d.filename?.match(/\.xls/i) ? <FileSpreadsheet size={16} /> : <Database size={16} />}
                    <span className="ds-text">
                      <span className="ds-name">{d.name}</span>
                      <span className="ds-meta">{indian(rows)} rows{d.tables.length > 1 ? ` · ${d.tables.length} tables` : ''}{d.questions ? ` · ${d.questions} Q` : ''}</span>
                    </span>
                  </button>
                )}
                {editing !== d.id && (
                  <span className="ds-actions">
                    <button className="icon-btn xs" aria-label={`Rename ${d.name}`} onClick={() => { setEditing(d.id); setName(d.name) }}><Pencil size={13} /></button>
                    <button className="icon-btn xs" aria-label={`Delete ${d.name}`} onClick={() => setConfirm(d)}><Trash2 size={13} /></button>
                  </span>
                )}
              </li>
            )
          })}
        </ul>
      </div>

      {active && (
        <div className="side-section grow">
          <div className="side-title"><span>Columns</span></div>
          {active.tables.map((t) => (
            <div key={t.name} className="schema-table">
              {active.tables.length > 1 && <div className="schema-name">{t.name}<span>{indian(t.rows)}</span></div>}
              {t.columns.map((c) => {
                const Icon = TYPE_ICON[c.kind] || Type
                return (
                  <button key={c.name} className="col-row" title={`${c.original || c.name} · click to add to your question`}
                    onClick={() => composer.current?.insert(c.name)}>
                    <span className="col-name"><Icon size={12} />{c.name}</span>
                    <span className={`col-type k-${c.kind}`}>{typeLabel(c)}</span>
                  </button>
                )
              })}
            </div>
          ))}
          <p className="side-note">The AI sees column names, types and a few sample values, never your full file.</p>
        </div>
      )}

      {confirm && (
        <Confirm title="Delete this dataset?" confirmLabel="Delete dataset"
          message={`"${confirm.name}" and all its questions will be removed from InsightBot. Your original file on your computer is not touched.`}
          onClose={() => setConfirm(null)}
          onConfirm={async () => {
            try { await api.removeDataset(confirm.id); toast('Dataset deleted', 'success'); await refreshDatasets() } catch (e) { toast(e.message, 'error') }
          }} />
      )}
    </aside>
  )
}
