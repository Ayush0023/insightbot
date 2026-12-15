import { describe, expect, it } from 'vitest'
import { compact, formatValue, indian, isMoney, label, toCSV } from '../lib/format'
import { adaptChart, chartOptions } from '../components/Chart'
import { TREND } from './helpers'

describe('format', () => {
  it('uses Indian digit grouping', () => {
    expect(indian(1234567)).toBe('12,34,567')
    expect(compact(480000, true)).toBe('₹4.8L')
    expect(compact(12000000)).toBe('1.2Cr')
  })
  it('adds ₹ only to money columns', () => {
    expect(isMoney('revenue')).toBe(true)
    expect(isMoney('quantity')).toBe(false)
    expect(formatValue(2500, { name: 'unit_price' })).toBe('₹2,500')
    expect(formatValue(12, { name: 'orders' })).toBe('12')
  })
  it('turns months into readable labels', () => {
    expect(label('2026-03')).toBe('Mar 2026')
    expect(label('2026-13')).toBe('2026-13')
    expect(formatValue('2026-11')).toBe('Nov 2026')
  })
  it('writes CSV with quotes where needed', () => {
    const csv = toCSV({ columns: [{ name: 'city' }, { name: 'n' }], rows: [['Delhi, NCR', 3], ['Pune', 1]] })
    expect(csv).toContain('"Delhi, NCR",3')
    expect(csv.startsWith('﻿')).toBe(true)
  })
})

describe('charts', () => {
  it('offers a line chart for a monthly trend', () => {
    const opts = chartOptions(TREND.result)
    expect(opts).toContain('line')
    expect(adaptChart(TREND.result, TREND.chart, 'bar').type).toBe('bar')
  })
})
