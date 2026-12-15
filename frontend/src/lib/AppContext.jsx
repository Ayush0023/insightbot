import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { api } from './api'

const Ctx = createContext(null)
export const useApp = () => useContext(Ctx)

function initialTheme() {
  const saved = typeof localStorage !== 'undefined' && localStorage.getItem('ib-theme')
  return saved || 'system'
}

export function AppProvider({ children }) {
  const [themePref, setThemePref] = useState(initialTheme)
  const [systemDark, setSystemDark] = useState(() => typeof matchMedia !== 'undefined' && matchMedia('(prefers-color-scheme: dark)').matches)
  const [showSql, setShowSql] = useState(() => localStorage.getItem('ib-sql') !== 'hide')
  const [llm, setLlm] = useState(null)
  const [datasets, setDatasets] = useState(null)
  const [activeId, setActiveId] = useState(() => localStorage.getItem('ib-active') || null)
  const [toasts, setToasts] = useState([])
  const [loadError, setLoadError] = useState(null)
  const composer = useRef(null) // {insert(text), setMode(mode, text), focus()}

  const theme = themePref === 'system' ? (systemDark ? 'dark' : 'light') : themePref
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('ib-theme', themePref)
  }, [theme, themePref])
  useEffect(() => {
    if (typeof matchMedia === 'undefined') return undefined
    const mq = matchMedia('(prefers-color-scheme: dark)')
    const on = (e) => setSystemDark(e.matches)
    mq.addEventListener?.('change', on)
    return () => mq.removeEventListener?.('change', on)
  }, [])
  useEffect(() => { localStorage.setItem('ib-sql', showSql ? 'show' : 'hide') }, [showSql])
  useEffect(() => { if (activeId) localStorage.setItem('ib-active', activeId); else localStorage.removeItem('ib-active') }, [activeId])

  const toast = useCallback((message, tone = 'info') => {
    const id = Math.random().toString(36).slice(2)
    setToasts((t) => [...t.slice(-3), { id, message, tone }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), tone === 'error' ? 6000 : 3200)
  }, [])

  const refreshDatasets = useCallback(async () => {
    try {
      const list = await api.datasets()
      setDatasets(list)
      setLoadError(null)
      setActiveId((cur) => (cur && list.some((d) => d.id === cur) ? cur : list[0]?.id || null))
      return list
    } catch (e) {
      setLoadError(e.message)
      setDatasets([])
      return []
    }
  }, [])

  const refreshLlm = useCallback(() => api.llmStatus().then(setLlm).catch(() => setLlm(null)), [])

  useEffect(() => { refreshDatasets(); refreshLlm() }, [refreshDatasets, refreshLlm])

  const upsertDataset = useCallback((meta) => {
    setDatasets((list) => {
      const rest = (list || []).filter((d) => d.id !== meta.id)
      return [meta, ...rest]
    })
    setActiveId(meta.id)
  }, [])

  const patchDataset = useCallback((id, patch) => {
    setDatasets((list) => (list || []).map((d) => (d.id === id ? { ...d, ...patch } : d)))
  }, [])

  const value = useMemo(() => ({
    theme, themePref, setThemePref, showSql, setShowSql, llm, refreshLlm,
    datasets, refreshDatasets, upsertDataset, patchDataset, loadError,
    activeId, setActiveId, active: datasets?.find((d) => d.id === activeId) || null,
    toasts, toast, composer,
  }), [theme, themePref, showSql, llm, refreshLlm, datasets, refreshDatasets, upsertDataset, patchDataset, loadError,
    activeId, toasts, toast])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
