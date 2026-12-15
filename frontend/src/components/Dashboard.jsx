import { LayoutDashboard, PinOff } from 'lucide-react'
import { api } from '../lib/api'
import { useApp } from '../lib/AppContext'
import Chart from './Chart'
import DataTable from './DataTable'

export default function Dashboard({ cells, onChange, onOpen }) {
  const { toast } = useApp()
  const pinned = cells.filter((c) => c.pinned)
  if (!pinned.length) {
    return (
      <div className="empty">
        <LayoutDashboard size={28} />
        <b>Your dashboard is empty</b>
        <span className="muted">Press “Pin to dashboard” on any answer to keep it here as a card.</span>
      </div>
    )
  }
  return (
    <div className="dash-grid">
      {pinned.map((c) => {
        const chart = c.chart && !['none', 'table'].includes(c.chart.type)
        return (
          <article key={c.id} className="dash-card">
            <div className="row between top">
              <button className="dash-q" onClick={() => onOpen(c.id)}>{c.question}</button>
              <button className="icon-btn" aria-label="Unpin" title="Unpin" onClick={async () => {
                try { onChange(await api.pin(c.id, false)) } catch (e) { toast(e.message, 'error') }
              }}><PinOff size={15} /></button>
            </div>
            {c.answer && <p className="dash-answer">{c.answer}</p>}
            {c.result && (chart ? <Chart result={c.result} chart={c.chart} /> : <DataTable result={c.result} maxHeight={220} compact />)}
          </article>
        )
      })}
    </div>
  )
}
