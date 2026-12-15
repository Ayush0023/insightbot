import { useState } from 'react'
import { CheckCircle2, Monitor, Moon, PlugZap, Sun, XCircle } from 'lucide-react'
import { useApp } from '../lib/AppContext'
import { api, DEMO } from '../lib/api'
import { CopyButton, Modal, Spinner } from './Common'

const ENV = `LLM_PROVIDER=auto
GROQ_API_KEY=paste-your-free-key-here`

export default function SettingsModal({ onClose }) {
  const { llm, refreshLlm, themePref, setThemePref, showSql, setShowSql } = useApp()
  const [test, setTest] = useState(null)
  const [busy, setBusy] = useState(false)

  const run = async () => {
    setBusy(true)
    try { setTest(await api.llmTest()) } catch (e) { setTest({ ok: false, message: e.message }) } finally { setBusy(false); refreshLlm() }
  }

  return (
    <Modal title="Settings" onClose={onClose}>
      <section className="set-section">
        <h3>AI model</h3>
        {DEMO ? (
          <p className="muted">This preview shows saved answers made with the sample files. Run InsightBot on your laptop to ask anything with your own free Gemini key.</p>
        ) : (
          <>
            <div className="set-card">
              <div className="row between">
                <div>
                  <div className="muted small">Provider</div>
                  <b>{llm ? (llm.available ? `${llm.provider} · ${llm.model}` : 'Offline rules (no AI)') : '…'}</b>
                </div>
                <button className="btn sm" onClick={run} disabled={busy}>{busy ? <Spinner /> : <PlugZap size={14} />}Test connection</button>
              </div>
              {llm?.error && <div className="note warn"><XCircle size={14} />{llm.error.message}{llm.error.hint ? ` ${llm.error.hint}` : ''}</div>}
              {test && (
                <div className={`note ${test.ok ? 'ok' : 'warn'}`}>
                  {test.ok ? <CheckCircle2 size={14} /> : <XCircle size={14} />}
                  {test.message}{test.hint ? ` ${test.hint}` : ''}
                </div>
              )}
              <div className="muted small">The agent may rewrite a failing query up to {llm?.max_fix_attempts ?? 2} times.</div>
            </div>
            {!llm?.available && (
              <div className="set-help">
                <b>Turn on AI (free)</b>
                <ol>
                  <li>Get a free key from Google AI Studio (aistudio.google.com/apikey).</li>
                  <li>Open <code>backend/.env</code> and set:</li>
                </ol>
                <div className="sql-block"><pre className="sql">{ENV}</pre><div className="sql-tools"><CopyButton text={ENV} /></div></div>
                <span className="muted small">Restart the backend, then press Test connection. Without a key it uses the free Pollinations AI, and offline rules if that is busy. Gemini and local Ollama work too, see the README.</span>
              </div>
            )}
          </>
        )}
      </section>
      <section className="set-section">
        <h3>Appearance</h3>
        <div className="seg">
          {[['light', Sun, 'Light'], ['dark', Moon, 'Dark'], ['system', Monitor, 'System']].map(([k, Icon, label]) => (
            <button key={k} className={themePref === k ? 'on' : ''} onClick={() => setThemePref(k)}><Icon size={14} />{label}</button>
          ))}
        </div>
        <label className="toggle">
          <input type="checkbox" checked={showSql} onChange={(e) => setShowSql(e.target.checked)} />
          <span className="track" />Show the SQL under each question
        </label>
      </section>
    </Modal>
  )
}
