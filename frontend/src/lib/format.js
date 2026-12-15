// Number and text formatting, Indian style (1,23,456 and ₹ for money columns).

const MONEY = /(revenue|sales|amount|price|salary|cost|budget|income|profit|spend|value|fees?|(^|_)(mrp|rs|inr)(_|$))/i

export function isMoney(name = '') {
  return MONEY.test(name) && !/(count|qty|quantity|units|percent|rate|orders|marks|score|_id$)/i.test(name)
}

export function indian(n, digits = 0) {
  if (n == null || Number.isNaN(n)) return '–'
  return Number(n).toLocaleString('en-IN', { maximumFractionDigits: digits, minimumFractionDigits: 0 })
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

// "2026-03" -> "Mar 2026" (months from strftime), anything else unchanged.
export function label(v) {
  const s = String(v ?? '–')
  const m = /^(\d{4})-(\d{2})$/.exec(s)
  return m && +m[2] >= 1 && +m[2] <= 12 ? `${MONTHS[+m[2] - 1]} ${m[1]}` : s
}

export function formatValue(v, col = {}) {
  if (v == null || v === '') return '–'
  if (typeof v === 'number') {
    const digits = Number.isInteger(v) ? 0 : 2
    return (isMoney(col.name) ? '₹' : '') + indian(v, digits)
  }
  if (typeof v === 'boolean') return v ? 'Yes' : 'No'
  return label(v)
}

// Short labels for chart axes: 4.8L, 1.2Cr, 12K.
export function compact(n, money = false) {
  if (n == null) return ''
  const a = Math.abs(n)
  const p = money ? '₹' : ''
  if (a >= 1e7) return `${p}${trim(n / 1e7)}Cr`
  if (a >= 1e5) return `${p}${trim(n / 1e5)}L`
  if (a >= 1e3) return `${p}${trim(n / 1e3)}K`
  return p + trim(n)
}
function trim(x) {
  return Number(x.toFixed(Math.abs(x) >= 100 ? 0 : Math.abs(x) >= 10 ? 1 : 2)).toString()
}

export function pretty(name = '') {
  const s = name.replace(/_/g, ' ').trim()
  return s.charAt(0).toUpperCase() + s.slice(1)
}

export function plural(n, word) {
  return `${indian(n)} ${word}${n === 1 ? '' : 's'}`
}

export function timeAgo(iso) {
  if (!iso) return ''
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
}

export function bytes(n) {
  if (!n) return ''
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}

export function toCSV(result) {
  const esc = (v) => {
    if (v == null) return ''
    const s = String(v)
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  const lines = [result.columns.map((c) => esc(c.name)).join(',')]
  for (const row of result.rows) lines.push(row.map(esc).join(','))
  return '﻿' + lines.join('\r\n')
}

export function download(filename, content, type = 'text/csv;charset=utf-8') {
  const blob = content instanceof Blob ? content : new Blob([content], { type })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function slug(s = '') {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40) || 'insightbot'
}
