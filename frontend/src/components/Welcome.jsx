import { useEffect, useState } from 'react'
import { ArrowRight, FileSpreadsheet, GraduationCap, ShoppingBag, Sparkles, UploadCloud, Users, Wrench } from 'lucide-react'
import { api } from '../lib/api'
import { useApp } from '../lib/AppContext'
import { Spinner } from './Common'

const ICONS = { sales: ShoppingBag, students: GraduationCap, hr: Users }

export function SampleCards({ compact }) {
  const { upsertDataset, toast } = useApp()
  const [samples, setSamples] = useState([])
  const [busy, setBusy] = useState(null)
  useEffect(() => { api.samples().then(setSamples).catch(() => setSamples([])) }, [])
  return (
    <div className={`samples ${compact ? 'compact' : ''}`}>
      {samples.map((s) => {
        const Icon = ICONS[s.key] || FileSpreadsheet
        return (
          <button key={s.key} className="sample" disabled={!!busy} onClick={async () => {
            setBusy(s.key)
            try { upsertDataset(await api.loadSample(s.key)) } catch (e) { toast(e.message, 'error') } finally { setBusy(null) }
          }}>
            <span className="sample-icon">{busy === s.key ? <Spinner /> : <Icon size={18} />}</span>
            <span className="sample-text"><b>{s.name}</b><span>{s.description}</span></span>
            <ArrowRight size={16} className="sample-go" />
          </button>
        )
      })}
    </div>
  )
}

export default function Welcome({ onPick, uploading }) {
  const [drag, setDrag] = useState(false)
  return (
    <div className="welcome">
      <div className="welcome-hero">
        <span className="eyebrow"><Sparkles size={14} />AI data analyst</span>
        <h1>Ask your spreadsheet anything.</h1>
        <p>Upload a CSV or Excel file and ask in Hinglish or English, like <i>“pichhle mahine sabse zyada kis product ki sale hui?”</i>. InsightBot writes the SQL, runs it, fixes its own mistakes and gives you the answer with a chart.</p>
      </div>
      <label className={`dropzone ${drag ? 'drag' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); onPick(e.dataTransfer.files) }}>
        <input type="file" accept=".csv,.tsv,.txt,.xlsx,.xlsm" hidden onChange={(e) => { onPick(e.target.files); e.target.value = '' }} />
        <span className="drop-icon">{uploading ? <Spinner size={22} /> : <UploadCloud size={26} />}</span>
        <b>{uploading ? 'Reading your file…' : 'Drop a file here or click to browse'}</b>
        <span className="muted">CSV, TSV or Excel (.xlsx) up to 20 MB. Each Excel sheet becomes its own table.</span>
      </label>
      <div className="welcome-or"><span>or start with sample data</span></div>
      <SampleCards />
      <div className="how">
        {[['Upload', 'Columns, types and dates are detected for you, even ₹1,200 style numbers.'],
          ['Ask', 'The agent writes read-only SQL. If it errors, it reads the error and fixes the query.'],
          ['Share', 'Answer, chart and a short report. Download CSV, save the chart or pin it to your dashboard.']].map(([t, d], i) => (
          <div key={t} className="how-step"><span className="how-n">{i + 1}</span><b>{t}</b><span className="muted">{d}</span></div>
        ))}
      </div>
      <p className="muted small center"><Wrench size={12} style={{ verticalAlign: -2 }} /> Your data stays on your computer. Only questions, column names and a few sample values go to the AI.</p>
    </div>
  )
}
