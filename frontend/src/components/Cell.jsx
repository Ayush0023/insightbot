import { useMemo, useRef, useState } from 'react'
import {
  AlertTriangle, BarChart3, CircleDot, Download, ImageDown, Lightbulb, LineChart, MoreHorizontal, PieChart,
  Pin, PinOff, RotateCw, ScatterChart, SquareCode, Table2, Trash2, Wand2,
} from 'lucide-react'
import { useApp } from '../lib/AppContext'
import { api } from '../lib/api'
import { download, slug, toCSV } from '../lib/format'
import Chart, { adaptChart, chartOptions, saveChartPng } from './Chart'
import { Confirm, CopyButton, Spinner } from './Common'
import DataTable from './DataTable'

const STEP_TONE = { done: 'ok', error: 'err', warning: 'warn' }
const CHART_ICON = { bar: BarChart3, line: LineChart, pie: PieChart, kpi: CircleDot, scatter: ScatterChart }

export function StepPills({ steps, open, setOpen }) {
  return (
    <div className="steps" role="list">
      {steps.map((s, i) => (
        <button key={i} role="listitem" className={`step ${STEP_TONE[s.status] || ''} ${open === i ? 'open' : ''}`}
          onClick={() => setOpen(open === i ? null : i)} aria-expanded={open === i} title={s.detail}>
          <span className="n">{i + 1}</span>{s.label}{s.status === 'error' && s.key !== 'fix' ? ': ' + short(s.detail) : ''}
        </button>
      ))}
    </div>
  )
}

const short = (t = '') => (t.length > 46 ? t.slice(0, 44) + '…' : t)

function StepDetail({ step }) {
  if (!step) return null
  return (
    <div className="step-detail">
      <div><b>{step.label}</b>{step.ms != null && <span className="muted"> · {step.ms} ms</span>}</div>
      {step.problem && <div className="problem"><AlertTriangle size={14} />{step.problem}</div>}
      {step.detail && <div className="muted">{step.detail}</div>}
      {step.sql && <pre className="sql small">{step.sql}</pre>}
    </div>
  )
}

export function PendingCell({ question, n, mode }) {
  const labels = mode === 'sql' ? ['Safety check', 'Run query'] : ['Write SQL', 'Safety check', 'Run query', 'Fix if needed', 'Answer']
  return (
    <article className="cell pending" aria-busy="true">
      <div className="cell-head"><span className="qn">Q{n}</span><div className="q">{question}</div><Spinner /></div>
      <div className="steps">{labels.map((l, i) => <span key={l} className="step running" style={{ animationDelay: `${i * 0.25}s` }}><span className="n">{i + 1}</span>{l}</span>)}</div>
      <div className="cell-body"><div className="skeleton" style={{ height: 18, width: '60%' }} /><div className="skeleton" style={{ height: 180 }} /></div>
    </article>
  )
}

export default function Cell({ cell, n, onChange, onRemove, onAsk }) {
  const { showSql, toast, composer, llm } = useApp()
  const [openStep, setOpenStep] = useState(null)
  const [busy, setBusy] = useState(false)
  const [menu, setMenu] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [view, setView] = useState(null) // chart type override
  const [tableOnly, setTableOnly] = useState(false)
  const svgRef = useRef(null)
  const result = cell.result
  const options = useMemo(() => (result ? chartOptions(result) : []), [result])
  const chart = result ? adaptChart(result, cell.chart || { type: 'none' }, view) : null
  const hasChart = chart && !['none', 'table'].includes(chart.type) && result.rows.length > 0
  const ok = cell.status === 'ok'
  const fixes = cell.steps?.filter((s) => s.key === 'fix' && s.status === 'done').length || 0

  const rerun = async () => {
    setBusy(true)
    try { onChange(await api.rerun(cell.id)) } catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }
  const pin = async () => {
    try { onChange(await api.pin(cell.id, !cell.pinned)); toast(cell.pinned ? 'Removed from dashboard' : 'Pinned to dashboard', 'success') } catch (e) { toast(e.message, 'error') }
  }

  const modeBadge = cell.mode === 'ai' ? `AI · ${cell.model || cell.provider}` : cell.mode === 'manual' ? 'Your SQL' : 'Offline rules'

  return (
    <article className={`cell ${ok ? '' : 'failed'}`} id={`cell-${cell.id}`}>
      <div className="cell-head">
        <span className="qn">Q{n}</span>
        <div className="q">{cell.question}</div>
        <div className="cell-badges">
          {fixes > 0 && <span className="badge ok"><Wand2 size={12} />Fixed {fixes} error{fixes > 1 ? 's' : ''}</span>}
          {!ok && <span className="badge err">Couldn't answer</span>}
          <span className="badge" title={cell.mode === 'rules' ? 'Answered by built-in rules (no AI key set)' : ''}>{modeBadge}</span>
          {cell.pinned && <span className="badge accent"><Pin size={11} />Pinned</span>}
        </div>
        <div className="cell-actions">
          {cell.mode !== 'manual' && <button className="icon-btn" onClick={rerun} disabled={busy} aria-label="Run again" title="Run again">{busy ? <Spinner /> : <RotateCw size={16} />}</button>}
          <div className="menu-wrap">
            <button className="icon-btn" onClick={() => setMenu(!menu)} aria-label="More actions" aria-expanded={menu}><MoreHorizontal size={16} /></button>
            {menu && (
              <div className="menu" onMouseLeave={() => setMenu(false)}>
                {cell.sql && <button onClick={() => { composer.current?.setMode('sql', cell.sql); setMenu(false) }}><SquareCode size={15} />Edit as SQL</button>}
                <button onClick={() => { pin(); setMenu(false) }}>{cell.pinned ? <PinOff size={15} /> : <Pin size={15} />}{cell.pinned ? 'Unpin' : 'Pin to dashboard'}</button>
                <button className="danger" onClick={() => { setConfirm(true); setMenu(false) }}><Trash2 size={15} />Delete question</button>
              </div>
            )}
          </div>
        </div>
      </div>

      {cell.steps?.length > 0 && (
        <>
          <StepPills steps={cell.steps} open={openStep} setOpen={setOpenStep} />
          {openStep != null && <StepDetail step={cell.steps[openStep]} />}
        </>
      )}

      {showSql && cell.sql && (
        <div className="sql-block">
          <pre className="sql">{cell.sql}</pre>
          <div className="sql-tools"><CopyButton text={cell.sql} label="Copy SQL" /></div>
        </div>
      )}

      <div className="cell-body">
        {cell.notes?.map((t) => <div key={t} className="note warn"><AlertTriangle size={14} />{t}</div>)}
        {!ok && (
          <div className="error-box">
            <b>{cell.error?.message || 'Something went wrong.'}</b>
            {cell.error?.hint && <span>{cell.error.hint}</span>}
            {cell.mode === 'rules' && !llm?.available && <span className="muted">Offline rules handle simple questions. Add a free Gemini key in backend/.env for any question and self-correction.</span>}
            <div className="row">
              {cell.mode !== 'manual' && <button className="btn sm" onClick={rerun} disabled={busy}><RotateCw size={14} />Try again</button>}
              {cell.sql && <button className="btn sm ghost" onClick={() => composer.current?.setMode('sql', cell.sql)}><SquareCode size={14} />Edit the SQL</button>}
            </div>
          </div>
        )}
        {ok && cell.answer && <p className="answer">{cell.answer}</p>}
        {ok && cell.assumptions?.length > 0 && (
          <ul className="assumptions">{cell.assumptions.map((a) => <li key={a}><Lightbulb size={13} />{a}</li>)}</ul>
        )}
        {ok && result && result.rows.length > 0 && (
          <>
            {(options.length > 1 || hasChart) && (
              <div className="view-bar">
                <div className="seg" role="group" aria-label="Chart type">
                  {options.map((o) => {
                    const Icon = CHART_ICON[o]
                    return <button key={o} className={!tableOnly && chart.type === o ? 'on' : ''} onClick={() => { setView(o); setTableOnly(false) }} aria-label={`${o} chart`} title={o}><Icon size={15} /></button>
                  })}
                  <button className={tableOnly || !hasChart ? 'on' : ''} onClick={() => setTableOnly(true)} aria-label="Table only" title="Table"><Table2 size={15} /></button>
                </div>
                <span className="muted small">{result.row_count} row{result.row_count === 1 ? '' : 's'}{result.truncated ? ' (first rows only)' : ''} · {result.ms} ms</span>
              </div>
            )}
            <div className={`result-grid ${hasChart && !tableOnly && chart.type !== 'kpi' ? 'two' : ''}`}>
              {hasChart && !tableOnly && <div className="chart-card"><Chart result={result} chart={chart} svgRef={svgRef} /></div>}
              {(tableOnly || !hasChart || chart.type !== 'kpi' || result.columns.length > chart.y.length) && (
                <DataTable result={result} maxHeight={hasChart && !tableOnly ? 300 : 380} />
              )}
            </div>
          </>
        )}
        {ok && result && result.rows.length === 0 && <div className="note">The query ran fine but no rows matched.</div>}
        {ok && cell.report?.length > 0 && (
          <div className="report"><b>Report</b><ul>{cell.report.map((r) => <li key={r}>{r}</li>)}</ul></div>
        )}
        {ok && cell.followups?.length > 0 && (
          <div className="followups">
            {cell.followups.map((f) => <button key={f} className="chip" onClick={() => onAsk(f)}>{f}</button>)}
          </div>
        )}
        {ok && result && result.rows.length > 0 && (
          <div className="cell-foot">
            <button className="btn sm ghost" onClick={() => download(`${slug(cell.question)}.csv`, toCSV(result))}><Download size={14} />Download CSV</button>
            {hasChart && chart.type !== 'kpi' && !tableOnly && (
              <button className="btn sm ghost" onClick={async () => {
                try { if (await saveChartPng(svgRef.current, `${slug(cell.question)}.png`)) toast('Chart saved', 'success') } catch { toast('Could not save the chart image.', 'error') }
              }}><ImageDown size={14} />Save chart PNG</button>
            )}
            <button className={`btn sm ${cell.pinned ? 'accent-soft' : 'ghost'}`} onClick={pin}>
              {cell.pinned ? <PinOff size={14} /> : <Pin size={14} />}{cell.pinned ? 'Unpin' : 'Pin to dashboard'}
            </button>
            <span className="spacer" />
            <span className="muted small">{cell.ms != null ? `Answered in ${cell.ms < 1000 ? `${cell.ms} ms` : `${(cell.ms / 1000).toFixed(1)} s`}` : ''}</span>
          </div>
        )}
      </div>

      {confirm && (
        <Confirm title="Delete this question?" message="The question and its answer will be removed from this notebook."
          onClose={() => setConfirm(false)}
          onConfirm={async () => { try { await api.removeCell(cell.id); onRemove(cell.id) } catch (e) { toast(e.message, 'error') } }} />
      )}
    </article>
  )
}
