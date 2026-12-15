import { Code2, LayoutDashboard, Menu, Moon, NotebookPen, Settings, Sun } from 'lucide-react'
import { useApp } from '../lib/AppContext'
import { DEMO } from '../lib/api'
import { indian } from '../lib/format'
import { Logo } from './Common'

export function AiPill({ onClick }) {
  const { llm } = useApp()
  let tone = 'muted'
  let text = 'Checking AI…'
  if (DEMO) { tone = 'ok'; text = 'Demo · saved answers' }
  else if (llm?.available) { tone = 'ok'; text = `${cap(llm.provider)} · ${llm.model}` }
  else if (llm?.error) { tone = 'warn'; text = 'AI key problem' }
  else if (llm) { tone = 'muted'; text = 'Offline rules' }
  return (
    <button className={`ai-pill ${tone}`} onClick={onClick} title={text} aria-label={`AI settings: ${text}`}>
      <span className="pulse" /><span className="ai-pill-text">{text}</span>
    </button>
  )
}

const cap = (s = '') => s.charAt(0).toUpperCase() + s.slice(1)

export default function Header({ view, setView, pinnedCount, onSettings, onMenu }) {
  const { active, showSql, setShowSql, theme, setThemePref } = useApp()
  const rows = active?.tables?.reduce((s, t) => s + t.rows, 0)
  return (
    <header className="header">
      <div className="header-left">
        <button className="icon-btn only-mobile" onClick={onMenu} aria-label="Open datasets"><Menu size={18} /></button>
        <div className="brand"><Logo /><span>InsightBot</span></div>
        {active && <span className="ds-chip" title={active.filename}>{active.name} · {indian(rows)} rows</span>}
      </div>
      {active && (
        <nav className="tabs" aria-label="View">
          <button className={view === 'notebook' ? 'on' : ''} onClick={() => setView('notebook')}><NotebookPen size={15} />Notebook</button>
          <button className={view === 'dashboard' ? 'on' : ''} onClick={() => setView('dashboard')}>
            <LayoutDashboard size={15} />Dashboard{pinnedCount ? <span className="count">{pinnedCount}</span> : null}
          </button>
        </nav>
      )}
      <div className="header-right">
        <AiPill onClick={onSettings} />
        <button className={`btn sm ${showSql ? '' : 'ghost'} hide-sm`} onClick={() => setShowSql(!showSql)} aria-pressed={!showSql}>
          <Code2 size={15} />{showSql ? 'Hide SQL' : 'Show SQL'}
        </button>
        <button className="icon-btn bordered" onClick={() => setThemePref(theme === 'dark' ? 'light' : 'dark')}
          aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'} title={theme === 'dark' ? 'Light mode' : 'Dark mode'}>
          {theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}
        </button>
        <button className="icon-btn bordered" onClick={onSettings} aria-label="Settings"><Settings size={17} /></button>
      </div>
    </header>
  )
}
