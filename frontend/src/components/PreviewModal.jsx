import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { api } from '../lib/api'
import { formatValue, indian } from '../lib/format'
import { Modal } from './Common'
import DataTable from './DataTable'
import { typeLabel } from './Sidebar'

const PAGE = 50

export default function PreviewModal({ dataset, onClose }) {
  const [table, setTable] = useState(dataset.tables[0].name)
  const [offset, setOffset] = useState(0)
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [tab, setTab] = useState('rows')
  const meta = dataset.tables.find((t) => t.name === table)

  useEffect(() => {
    let live = true
    setData(null)
    api.preview(dataset.id, table, PAGE, offset).then((d) => live && setData(d)).catch((e) => live && setError(e.message))
    return () => { live = false }
  }, [dataset.id, table, offset])

  return (
    <Modal title={`Preview · ${dataset.name}`} onClose={onClose} wide>
      <div className="row between">
        <div className="seg">
          {dataset.tables.map((t) => (
            <button key={t.name} className={t.name === table ? 'on' : ''} onClick={() => { setTable(t.name); setOffset(0) }}>{t.name}</button>
          ))}
        </div>
        <div className="seg">
          <button className={tab === 'rows' ? 'on' : ''} onClick={() => setTab('rows')}>Rows</button>
          <button className={tab === 'profile' ? 'on' : ''} onClick={() => setTab('profile')}>Column summary</button>
        </div>
      </div>
      {tab === 'rows' && (
        <>
          {error && <div className="error-box">{error}</div>}
          {!data && !error && <div className="skeleton" style={{ height: 320 }} />}
          {data && <DataTable result={data} maxHeight={420} />}
          <div className="row between">
            <span className="muted small">Rows {indian(offset + 1)}–{indian(Math.min(offset + PAGE, meta.rows))} of {indian(meta.rows)}</span>
            <div className="row">
              <button className="btn sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}><ChevronLeft size={14} />Previous</button>
              <button className="btn sm" disabled={offset + PAGE >= meta.rows} onClick={() => setOffset(offset + PAGE)}>Next<ChevronRight size={14} /></button>
            </div>
          </div>
        </>
      )}
      {tab === 'profile' && (
        <div className="profile-grid">
          {meta.columns.map((c) => (
            <div key={c.name} className="profile">
              <div className="row between"><b className="mono">{c.name}</b><span className={`col-type k-${c.kind}`}>{typeLabel(c)}</span></div>
              {c.original && c.original !== c.name && <div className="muted small">From “{c.original}”</div>}
              <div className="profile-stats">
                <span><b>{indian(c.distinct)}</b> distinct</span>
                <span><b>{indian(c.nulls)}</b> empty</span>
                {c.min != null && <span>min <b>{formatValue(c.min, c)}</b></span>}
                {c.max != null && <span>max <b>{formatValue(c.max, c)}</b></span>}
              </div>
              {c.top_values?.length > 0 && <div className="mini-chips">{c.top_values.slice(0, 6).map((v) => <span key={v}>{v}</span>)}</div>}
            </div>
          ))}
        </div>
      )}
    </Modal>
  )
}
