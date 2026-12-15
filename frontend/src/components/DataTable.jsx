import { useMemo, useState } from 'react'
import { ArrowDown, ArrowUp } from 'lucide-react'
import { formatValue, pretty } from '../lib/format'

export default function DataTable({ result, maxHeight = 320, compact }) {
  const [sort, setSort] = useState(null) // {i, dir}
  const rows = useMemo(() => {
    if (!sort) return result.rows
    const { i, dir } = sort
    return [...result.rows].sort((a, b) => {
      const x = a[i]
      const y = b[i]
      if (x == null) return 1
      if (y == null) return -1
      return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y))) * dir
    })
  }, [result, sort])
  const click = (i) => setSort((s) => (s?.i === i ? (s.dir === -1 ? null : { i, dir: -1 }) : { i, dir: 1 }))
  return (
    <div className={`table-wrap ${compact ? 'compact' : ''}`} style={{ maxHeight }}>
      <table className="tb">
        <thead>
          <tr>
            {result.columns.map((c, i) => (
              <th key={c.name} scope="col" className={c.kind === 'number' ? 'num' : ''}>
                <button onClick={() => click(i)} title={`Sort by ${pretty(c.name)}`}>
                  {c.name}
                  {sort?.i === i && (sort.dir === 1 ? <ArrowUp size={12} /> : <ArrowDown size={12} />)}
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, j) => (
            <tr key={j}>
              {r.map((v, i) => (
                <td key={i} className={result.columns[i].kind === 'number' ? 'num' : ''}>{formatValue(v, result.columns[i])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
