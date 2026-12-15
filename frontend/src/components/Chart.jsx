import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { compact, download, formatValue, isMoney, label, pretty } from '../lib/format'

// Hand-made SVG charts (no chart library): bar, line, donut, scatter and KPI tiles.
// Colors come from CSS variables so light and dark mode each get their own validated steps.

const SERIES = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)', 'var(--s5)', 'var(--s6)', 'var(--s7)', 'var(--s8)']

function useWidth(ref, fallback = 560) {
  const [w, setW] = useState(fallback)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return undefined
    const set = () => setW(Math.max(260, el.clientWidth || fallback))
    set()
    if (typeof ResizeObserver === 'undefined') return undefined
    const ro = new ResizeObserver(set)
    ro.observe(el)
    return () => ro.disconnect()
  }, [ref, fallback])
  return w
}

function niceTicks(min, max, count = 4) {
  if (min === max) { max = min + 1; min = Math.min(0, min) }
  const span = max - min
  const step0 = span / count
  const mag = 10 ** Math.floor(Math.log10(step0))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= step0) || step0
  const lo = Math.floor(min / step) * step
  const hi = Math.ceil(max / step) * step
  const ticks = []
  for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Number(v.toFixed(10)))
  return ticks
}

function colIndex(result, name) {
  return result.columns.findIndex((c) => c.name === name)
}

function Tooltip({ tip }) {
  if (!tip) return null
  return (
    <div className="chart-tip" style={{ left: tip.x, top: tip.y }} role="status">
      {tip.title && <div className="chart-tip-title">{tip.title}</div>}
      {tip.lines.map((l) => (
        <div key={l.label} className="chart-tip-line">
          {l.color && <span className="dot" style={{ background: l.color }} />}
          <span className="muted">{l.label}</span>
          <b>{l.value}</b>
        </div>
      ))}
    </div>
  )
}

function Legend({ items }) {
  if (items.length < 2) return null
  return (
    <div className="chart-legend">
      {items.map((it) => (
        <span key={it.label}><span className="dot" style={{ background: it.color }} />{it.label}</span>
      ))}
    </div>
  )
}

// ---- KPI -----------------------------------------------------------------------------------
function Kpi({ result, chart }) {
  const row = result.rows[0] || []
  const labelIdx = chart.label ? colIndex(result, chart.label) : -1
  return (
    <div className="kpi-row">
      {chart.y.map((name) => {
        const i = colIndex(result, name)
        return (
          <div className="kpi" key={name}>
            <div className="kpi-label">{pretty(name)}{labelIdx >= 0 ? ` · ${row[labelIdx]}` : ''}</div>
            <div className="kpi-value">{formatValue(row[i], result.columns[i])}</div>
          </div>
        )
      })}
    </div>
  )
}

// ---- Bars ----------------------------------------------------------------------------------
function Bars({ result, chart, width, svgRef }) {
  const [tip, setTip] = useState(null)
  const xi = colIndex(result, chart.x)
  const ys = chart.y.map((n) => colIndex(result, n))
  const money = isMoney(chart.y[0])
  const rows = result.rows.slice(0, 40)
  const values = rows.flatMap((r) => ys.map((i) => Number(r[i]) || 0))
  const max = Math.max(0, ...values)
  const min = Math.min(0, ...values)
  const ticks = niceTicks(min, max)
  const lo = ticks[0]
  const hi = ticks[ticks.length - 1]
  const multi = ys.length > 1
  const color = (k, r) => (multi ? SERIES[k] : Number(r[ys[0]]) === max ? 'var(--chart-accent)' : 'var(--chart-soft)')
  const lines = (r) => ys.map((i, k) => ({ label: pretty(chart.y[k]), value: formatValue(r[i], result.columns[i]), color: multi ? SERIES[k] : null }))

  if (chart.horizontal) {
    const labelW = Math.min(180, Math.max(70, ...rows.map((r) => String(r[xi]).length * 6.6)))
    const band = 30
    const h = rows.length * band + 28
    const plotW = width - labelW - 56
    const sx = (v) => ((v - lo) / (hi - lo)) * plotW
    const barH = Math.min(18, (band - 10) / ys.length)
    return (
      <div className="chart-wrap" onMouseLeave={() => setTip(null)}>
        <svg ref={svgRef} width={width} height={h} role="img" aria-label={`Bar chart of ${chart.y.join(', ')} by ${chart.x}`}>
          <g transform={`translate(${labelW},6)`}>
            {ticks.map((t) => (
              <g key={t} transform={`translate(${sx(t)},0)`}>
                <line y2={rows.length * band} className="grid" />
                <text y={rows.length * band + 16} className="axis" textAnchor="middle">{compact(t, money)}</text>
              </g>
            ))}
            {rows.map((r, j) => (
              <g key={j} transform={`translate(0,${j * band})`}
                onMouseMove={(e) => setTip({ x: e.nativeEvent.offsetX + 14, y: e.nativeEvent.offsetY + 10, title: label(r[xi]), lines: lines(r) })}>
                <rect x={-labelW} width={width} height={band} fill="transparent" />
                <text x={-10} y={band / 2 + 4} className="axis label" textAnchor="end">{truncate(r[xi], 24)}</text>
                {ys.map((i, k) => {
                  const v = Number(r[i]) || 0
                  const x0 = sx(Math.min(0, v))
                  const w = Math.max(1, Math.abs(sx(v) - sx(0)))
                  return <rect key={k} x={x0} y={(band - barH * ys.length) / 2 + k * barH} width={w} height={barH - 2} rx={4} fill={color(k, r)} />
                })}
                {!multi && <text x={sx(Number(r[ys[0]]) || 0) + 6} y={band / 2 + 4} className="value">{compact(Number(r[ys[0]]), money)}</text>}
              </g>
            ))}
          </g>
        </svg>
        <Legend items={multi ? chart.y.map((n, k) => ({ label: pretty(n), color: SERIES[k] })) : []} />
        <Tooltip tip={tip} />
      </div>
    )
  }

  const h = 260
  const pad = { l: 52, r: 12, t: 22, b: 46 }
  const plotW = width - pad.l - pad.r
  const plotH = h - pad.t - pad.b
  const band = plotW / rows.length
  const groupW = Math.min(56, band * 0.7)
  const barW = groupW / ys.length
  const sy = (v) => plotH - ((v - lo) / (hi - lo)) * plotH
  const rotate = rows.length > 6 || rows.some((r) => String(r[xi]).length > 10)
  return (
    <div className="chart-wrap" onMouseLeave={() => setTip(null)}>
      <svg ref={svgRef} width={width} height={h + (rotate ? 24 : 0)} role="img" aria-label={`Bar chart of ${chart.y.join(', ')} by ${chart.x}`}>
        <g transform={`translate(${pad.l},${pad.t})`}>
          {ticks.map((t) => (
            <g key={t} transform={`translate(0,${sy(t)})`}>
              <line x2={plotW} className={t === 0 ? 'baseline' : 'grid'} />
              <text x={-8} y={4} className="axis" textAnchor="end">{compact(t, money)}</text>
            </g>
          ))}
          {rows.map((r, j) => {
            const cx = j * band + band / 2
            return (
              <g key={j} onMouseMove={(e) => setTip({ x: e.nativeEvent.offsetX + 14, y: e.nativeEvent.offsetY + 10, title: label(r[xi]), lines: lines(r) })}>
                <rect x={j * band} width={band} height={plotH} fill="transparent" />
                {ys.map((i, k) => {
                  const v = Number(r[i]) || 0
                  const y0 = sy(Math.max(0, v))
                  const bh = Math.max(1, Math.abs(sy(v) - sy(0)))
                  return <rect key={k} x={cx - groupW / 2 + k * barW + 1} y={y0} width={Math.max(2, barW - 2)} height={bh} rx={4} fill={color(k, r)} />
                })}
                {!multi && rows.length <= 12 && (
                  <text x={cx} y={sy(Math.max(0, Number(r[ys[0]]) || 0)) - 6} className="value" textAnchor="middle">{compact(Number(r[ys[0]]), money)}</text>
                )}
                <text className="axis label" textAnchor={rotate ? 'end' : 'middle'}
                  transform={rotate ? `translate(${cx + 4},${plotH + 14}) rotate(-35)` : `translate(${cx},${plotH + 18})`}>
                  {truncate(r[xi], rotate ? 16 : 14)}
                </text>
              </g>
            )
          })}
        </g>
      </svg>
      <Legend items={multi ? chart.y.map((n, k) => ({ label: pretty(n), color: SERIES[k] })) : []} />
      <Tooltip tip={tip} />
    </div>
  )
}

function truncate(v, n) {
  const s = label(v)
  return s.length > n ? s.slice(0, n - 1) + '…' : s
}

// ---- Lines ---------------------------------------------------------------------------------
function Lines({ result, chart, width, svgRef }) {
  const [hover, setHover] = useState(null)
  const xi = colIndex(result, chart.x)
  const money = isMoney(chart.y[0])
  const { xs, series } = useMemo(() => {
    const xs = [...new Set(result.rows.map((r) => String(r[xi])))]
    if (chart.series) {
      const si = colIndex(result, chart.series)
      const yi = colIndex(result, chart.y[0])
      const totals = new Map()
      result.rows.forEach((r) => totals.set(String(r[si]), (totals.get(String(r[si])) || 0) + (Number(r[yi]) || 0)))
      const keep = [...totals.entries()].sort((a, b) => b[1] - a[1]).slice(0, 7).map(([k]) => k)
      const names = totals.size > 7 ? [...keep, 'Other'] : keep
      const series = names.map((name) => ({ name, values: xs.map(() => 0) }))
      result.rows.forEach((r) => {
        const k = keep.includes(String(r[si])) ? String(r[si]) : 'Other'
        const s = series.find((x) => x.name === k)
        s.values[xs.indexOf(String(r[xi]))] += Number(r[yi]) || 0
      })
      return { xs, series }
    }
    return {
      xs,
      series: chart.y.map((name) => {
        const yi = colIndex(result, name)
        return { name: pretty(name), values: xs.map((x) => { const r = result.rows.find((row) => String(row[xi]) === x); return r ? Number(r[yi]) : null }) }
      }),
    }
  }, [result, chart, xi])
  const multi = series.length > 1
  const all = series.flatMap((s) => s.values).filter((v) => v != null)
  const ticks = niceTicks(Math.min(0, ...all), Math.max(...all))
  const lo = ticks[0]
  const hi = ticks[ticks.length - 1]
  const h = 260
  const pad = { l: 52, r: 28, t: 16, b: 36 }
  const plotW = width - pad.l - pad.r
  const plotH = h - pad.t - pad.b
  const sx = (j) => (xs.length === 1 ? plotW / 2 : (j / (xs.length - 1)) * plotW)
  const sy = (v) => plotH - ((v - lo) / (hi - lo)) * plotH
  const every = Math.ceil(xs.length / Math.max(2, Math.floor(plotW / 70)))
  const col = (k) => (multi ? SERIES[k] : 'var(--chart-accent)')
  const move = (e) => {
    const box = e.currentTarget.getBoundingClientRect()
    const x = e.clientX - box.left - pad.l
    const j = Math.max(0, Math.min(xs.length - 1, Math.round((x / plotW) * (xs.length - 1))))
    setHover({ j, px: e.clientX - box.left, py: e.clientY - box.top })
  }
  return (
    <div className="chart-wrap">
      <svg ref={svgRef} width={width} height={h} role="img" aria-label={`Line chart of ${chart.y.join(', ')} over ${chart.x}`}
        onMouseMove={move} onMouseLeave={() => setHover(null)}>
        <defs>
          <linearGradient id="ib-area" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="var(--chart-accent)" stopOpacity="0.22" />
            <stop offset="100%" stopColor="var(--chart-accent)" stopOpacity="0" />
          </linearGradient>
        </defs>
        <g transform={`translate(${pad.l},${pad.t})`}>
          {ticks.map((t) => (
            <g key={t} transform={`translate(0,${sy(t)})`}>
              <line x2={plotW} className={t === 0 ? 'baseline' : 'grid'} />
              <text x={-8} y={4} className="axis" textAnchor="end">{compact(t, money)}</text>
            </g>
          ))}
          {xs.map((x, j) => ((j % every === 0 && (xs.length - 1 - j >= every || j === xs.length - 1)) || j === xs.length - 1) && (
            <text key={x} x={sx(j)} y={plotH + 20} className="axis label" textAnchor="middle">{truncate(x, 10)}</text>
          ))}
          {!multi && series[0] && (
            <path fill="url(#ib-area)" d={`M${sx(0)},${sy(lo)} ` + series[0].values.map((v, j) => `L${sx(j)},${sy(v ?? lo)}`).join(' ') + ` L${sx(xs.length - 1)},${sy(lo)} Z`} />
          )}
          {series.map((s, k) => (
            <path key={s.name} fill="none" stroke={col(k)} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"
              d={s.values.map((v, j) => (v == null ? '' : `${j === 0 || s.values[j - 1] == null ? 'M' : 'L'}${sx(j)},${sy(v)}`)).join(' ')} />
          ))}
          {hover && (
            <g>
              <line x1={sx(hover.j)} x2={sx(hover.j)} y2={plotH} className="crosshair" />
              {series.map((s, k) => s.values[hover.j] != null && (
                <circle key={s.name} cx={sx(hover.j)} cy={sy(s.values[hover.j])} r="4.5" fill={col(k)} stroke="var(--panel)" strokeWidth="2" />
              ))}
            </g>
          )}
        </g>
      </svg>
      <Legend items={multi ? series.map((s, k) => ({ label: s.name, color: SERIES[k] })) : []} />
      <Tooltip tip={hover && {
        x: Math.min(hover.px + 14, width - 170), y: hover.py + 10, title: label(xs[hover.j]),
        lines: series.map((s, k) => ({ label: s.name, value: formatValue(s.values[hover.j], { name: chart.y[0] }), color: multi ? SERIES[k] : null })),
      }} />
    </div>
  )
}

// ---- Donut ---------------------------------------------------------------------------------
function Donut({ result, chart, width, svgRef }) {
  const [hover, setHover] = useState(null)
  const xi = colIndex(result, chart.x)
  const yi = colIndex(result, chart.y[0])
  const rows = result.rows.slice(0, 8)
  const total = rows.reduce((s, r) => s + (Number(r[yi]) || 0), 0) || 1
  const size = Math.min(220, width * 0.45)
  const R = size / 2
  const r0 = R * 0.62
  let angle = -Math.PI / 2
  const arcs = rows.map((r, k) => {
    const v = Number(r[yi]) || 0
    const a0 = angle
    const a1 = angle + (v / total) * Math.PI * 2
    angle = a1
    return { r, k, v, a0, a1 }
  })
  const pt = (a, rad) => [R + rad * Math.cos(a), R + rad * Math.sin(a)]
  const path = ({ a0, a1 }) => {
    const gap = rows.length > 1 ? 0.012 : 0
    const b0 = a0 + gap
    const b1 = Math.max(b0 + 0.001, a1 - gap)
    const large = b1 - b0 > Math.PI ? 1 : 0
    const [x0, y0] = pt(b0, R)
    const [x1, y1] = pt(b1, R)
    const [x2, y2] = pt(b1, r0)
    const [x3, y3] = pt(b0, r0)
    if (rows.length === 1) return `M${R},0 A${R},${R} 0 1,1 ${R - 0.01},0 L${R - 0.01},${R - r0} A${r0},${r0} 0 1,0 ${R},${R - r0} Z`
    return `M${x0},${y0} A${R},${R} 0 ${large},1 ${x1},${y1} L${x2},${y2} A${r0},${r0} 0 ${large},0 ${x3},${y3} Z`
  }
  const focus = hover != null ? arcs[hover] : null
  return (
    <div className="donut">
      <svg ref={svgRef} width={size} height={size} role="img" aria-label={`Donut chart of ${chart.y[0]} by ${chart.x}`}>
        {arcs.map((a) => (
          <path key={a.k} d={path(a)} fill={SERIES[a.k]} opacity={hover == null || hover === a.k ? 1 : 0.35}
            onMouseEnter={() => setHover(a.k)} onMouseLeave={() => setHover(null)} />
        ))}
        <text x={R} y={R - 4} textAnchor="middle" className="donut-big">
          {focus ? `${Math.round((focus.v / total) * 100)}%` : compact(total, isMoney(chart.y[0]))}
        </text>
        <text x={R} y={R + 16} textAnchor="middle" className="axis">{focus ? truncate(focus.r[xi], 16) : 'Total'}</text>
      </svg>
      <ul className="donut-legend">
        {arcs.map((a) => (
          <li key={a.k} onMouseEnter={() => setHover(a.k)} onMouseLeave={() => setHover(null)} className={hover === a.k ? 'on' : ''}>
            <span className="dot" style={{ background: SERIES[a.k] }} />
            <span className="name">{label(a.r[xi])}</span>
            <b>{formatValue(a.v, result.columns[yi])}</b>
            <span className="muted">{Math.round((a.v / total) * 100)}%</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

// ---- Scatter -------------------------------------------------------------------------------
function Scatter({ result, chart, width, svgRef }) {
  const [tip, setTip] = useState(null)
  const xi = colIndex(result, chart.x)
  const yi = colIndex(result, chart.y[0])
  const pts = result.rows.map((r) => [Number(r[xi]), Number(r[yi])]).filter(([a, b]) => Number.isFinite(a) && Number.isFinite(b))
  const xt = niceTicks(Math.min(...pts.map((p) => p[0])), Math.max(...pts.map((p) => p[0])))
  const yt = niceTicks(Math.min(...pts.map((p) => p[1])), Math.max(...pts.map((p) => p[1])))
  const h = 280
  const pad = { l: 52, r: 16, t: 14, b: 44 }
  const plotW = width - pad.l - pad.r
  const plotH = h - pad.t - pad.b
  const sx = (v) => ((v - xt[0]) / (xt[xt.length - 1] - xt[0])) * plotW
  const sy = (v) => plotH - ((v - yt[0]) / (yt[yt.length - 1] - yt[0])) * plotH
  return (
    <div className="chart-wrap" onMouseLeave={() => setTip(null)}>
      <svg ref={svgRef} width={width} height={h} role="img" aria-label={`Scatter of ${chart.y[0]} against ${chart.x}`}>
        <g transform={`translate(${pad.l},${pad.t})`}>
          {yt.map((t) => <g key={t} transform={`translate(0,${sy(t)})`}><line x2={plotW} className="grid" /><text x={-8} y={4} className="axis" textAnchor="end">{compact(t)}</text></g>)}
          {xt.map((t) => <text key={t} x={sx(t)} y={plotH + 18} className="axis" textAnchor="middle">{compact(t)}</text>)}
          <text x={plotW / 2} y={plotH + 36} className="axis" textAnchor="middle">{pretty(chart.x)}</text>
          {pts.slice(0, 500).map(([a, b], j) => (
            <circle key={j} cx={sx(a)} cy={sy(b)} r="4.5" fill="var(--chart-accent)" fillOpacity="0.7" stroke="var(--panel)" strokeWidth="1.5"
              onMouseEnter={() => setTip({ x: pad.l + sx(a) + 12, y: pad.t + sy(b) + 8, title: null, lines: [
                { label: pretty(chart.x), value: formatValue(a) }, { label: pretty(chart.y[0]), value: formatValue(b) }] })} />
          ))}
        </g>
      </svg>
      <Tooltip tip={tip} />
    </div>
  )
}

export function chartOptions(result) {
  // Which chart types make sense for this result shape (for the chart switcher).
  const kinds = result.columns.map((c) => c.kind)
  const nums = kinds.filter((k) => k === 'number').length
  const opts = []
  if (result.rows.length === 1 && nums) opts.push('kpi')
  if (result.rows.length > 1 && nums && kinds.some((k) => k !== 'number')) opts.push('bar', 'line')
  if (result.rows.length > 1 && result.rows.length <= 8 && nums === 1 && kinds.length === 2) opts.push('pie')
  if (nums >= 2 && kinds.every((k) => k === 'number')) opts.push('scatter')
  return opts
}

export function adaptChart(result, chart, type) {
  // Build a chart spec of another type from the same result, used by the switcher.
  if (!type || type === chart.type) return chart
  const cols = result.columns
  const num = cols.filter((c) => c.kind === 'number').map((c) => c.name)
  const label = cols.find((c) => c.kind !== 'number')?.name
  if (type === 'kpi') return { type, y: num.slice(0, 4) }
  if (type === 'scatter') return { type, x: num[0], y: [num[1]] }
  if (type === 'pie') return { type, x: label, y: [num[0]] }
  return { type, x: label, y: num.slice(0, 3), series: null, horizontal: type === 'bar' && (result.rows.length > 8) }
}

export default function Chart({ result, chart, svgRef }) {
  const box = useRef(null)
  const width = useWidth(box)
  const ok = result && result.rows.length && chart && !['none', 'table'].includes(chart.type)
  if (!ok) return null
  return (
    <div ref={box} className="chart">
      {chart.type === 'kpi' && <Kpi result={result} chart={chart} />}
      {chart.type === 'bar' && <Bars result={result} chart={chart} width={width} svgRef={svgRef} />}
      {chart.type === 'line' && <Lines result={result} chart={chart} width={width} svgRef={svgRef} />}
      {chart.type === 'pie' && <Donut result={result} chart={chart} width={width} svgRef={svgRef} />}
      {chart.type === 'scatter' && <Scatter result={result} chart={chart} width={width} svgRef={svgRef} />}
    </div>
  )
}

// Save the chart as a PNG. CSS variables are resolved into plain colors first.
export async function saveChartPng(svg, filename) {
  if (!svg) return false
  const clone = svg.cloneNode(true)
  const src = svg.querySelectorAll('*')
  const dst = clone.querySelectorAll('*')
  src.forEach((el, i) => {
    const cs = getComputedStyle(el)
    const d = dst[i]
    for (const p of ['fill', 'stroke', 'stroke-width', 'opacity', 'fill-opacity', 'stop-color', 'stop-opacity', 'font-size', 'font-weight', 'font-family']) {
      const v = cs.getPropertyValue(p)
      if (v) d.style.setProperty(p, v)
    }
  })
  const w = svg.width.baseVal.value
  const h = svg.height.baseVal.value
  clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg')
  clone.setAttribute('width', w)
  clone.setAttribute('height', h)
  const bg = getComputedStyle(document.documentElement).getPropertyValue('--panel').trim() || '#ffffff'
  const data = new XMLSerializer().serializeToString(clone)
  const img = new Image()
  const url = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(data)
  await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = url })
  const scale = 2
  const pad = 24
  const canvas = document.createElement('canvas')
  canvas.width = (w + pad * 2) * scale
  canvas.height = (h + pad * 2) * scale
  const ctx = canvas.getContext('2d')
  ctx.scale(scale, scale)
  ctx.fillStyle = bg
  ctx.fillRect(0, 0, w + pad * 2, h + pad * 2)
  ctx.drawImage(img, pad, pad, w, h)
  const blob = await new Promise((res) => canvas.toBlob(res, 'image/png'))
  download(filename, blob)
  return true
}
