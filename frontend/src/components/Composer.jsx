import { useEffect, useImperativeHandle, useRef, useState } from 'react'
import { CornerDownLeft, History, MessageSquareText, SquareCode } from 'lucide-react'
import { useApp } from '../lib/AppContext'
import { Spinner } from './Common'

export default function Composer({ n, busy, onAsk, onSql, suggestions }) {
  const { composer } = useApp()
  const [mode, setMode] = useState('ask')
  const [text, setText] = useState('')
  const [context, setContext] = useState(() => localStorage.getItem('ib-context') !== 'off')
  const ref = useRef(null)

  useEffect(() => { localStorage.setItem('ib-context', context ? 'on' : 'off') }, [context])
  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, mode === 'sql' ? 260 : 160) + 'px'
  }, [text, mode])

  useImperativeHandle(composer, () => ({
    insert: (word) => {
      setText((t) => (t && !t.endsWith(' ') ? `${t} ${word} ` : `${t}${word} `))
      ref.current?.focus()
    },
    setMode: (m, value) => {
      setMode(m)
      if (value != null) setText(value)
      setTimeout(() => { ref.current?.focus(); ref.current?.scrollIntoView({ block: 'center', behavior: 'smooth' }) }, 0)
    },
    focus: () => ref.current?.focus(),
  }), [])

  useEffect(() => {
    const key = (e) => {
      if (e.key === '/' && !['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName)) { e.preventDefault(); ref.current?.focus() }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [])

  const submit = () => {
    const q = text.trim()
    if (!q || busy) return
    if (mode === 'sql') onSql(q)
    else onAsk(q, context)
    setText('')
  }

  return (
    <div className="composer-wrap">
      {suggestions?.length > 0 && mode === 'ask' && (
        <div className="suggest-row">
          {suggestions.map((s) => <button key={s} className="chip" disabled={busy} onClick={() => onAsk(s, context)}>{s}</button>)}
        </div>
      )}
      <div className={`composer ${mode}`}>
        <span className="qn">Q{n}</span>
        <textarea ref={ref} rows={1} value={text} onChange={(e) => setText(e.target.value)}
          aria-label={mode === 'sql' ? 'SQL query' : 'Your question'}
          placeholder={mode === 'sql' ? 'SELECT city, SUM(quantity) FROM sales_2026 GROUP BY city' : 'Ask a question, e.g. kaunsa city sabse aage hai?'}
          onKeyDown={(e) => { if (e.key === 'Enter' && (mode === 'ask' ? !e.shiftKey : e.ctrlKey || e.metaKey)) { e.preventDefault(); submit() } }} />
        <button className="btn primary run" onClick={submit} disabled={busy || !text.trim()}>
          {busy ? <Spinner /> : <CornerDownLeft size={16} />}Run
        </button>
      </div>
      <div className="composer-foot">
        <div className="seg small" role="group" aria-label="Input mode">
          <button className={mode === 'ask' ? 'on' : ''} onClick={() => setMode('ask')}><MessageSquareText size={14} />Ask</button>
          <button className={mode === 'sql' ? 'on' : ''} onClick={() => setMode('sql')}><SquareCode size={14} />SQL</button>
        </div>
        {mode === 'ask' && (
          <label className="toggle" title="Lets you ask follow-ups like 'and for Delhi?'">
            <input type="checkbox" checked={context} onChange={(e) => setContext(e.target.checked)} />
            <span className="track" /><History size={14} />Remember earlier questions
          </label>
        )}
        <span className="spacer" />
        <span className="muted small hide-sm">{mode === 'sql' ? 'Ctrl + Enter to run · read-only queries only' : 'Enter to run · Shift + Enter for a new line · / to focus'}</span>
      </div>
    </div>
  )
}
