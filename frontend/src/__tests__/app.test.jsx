import { beforeEach, describe, expect, it } from 'vitest'
import { fireEvent, screen, waitFor } from '@testing-library/react'
import { FIXED, LLM, SALES, SAMPLES, TREND, mockApi, renderApp } from './helpers'

beforeEach(() => { localStorage.clear(); document.documentElement.dataset.theme = 'light' })

describe('App', () => {
  it('shows the welcome screen and samples when there is no data', async () => {
    mockApi({ '/api/datasets': [], '/api/samples': SAMPLES, '/api/llm/status': LLM })
    renderApp()
    expect(await screen.findByText('Ask your spreadsheet anything.')).toBeInTheDocument()
    expect(await screen.findByText('Electronics shop sales 2026')).toBeInTheDocument()
  })

  it('shows the self-correction badge and the trend answer', async () => {
    mockApi({ '/api/datasets': [SALES], '/api/llm/status': LLM, [`/api/datasets/${SALES.id}/cells`]: [FIXED, TREND] })
    renderApp()
    expect(await screen.findByText('Fixed 1 error')).toBeInTheDocument()
    expect(screen.getAllByText(/Revenue went from/).length).toBeGreaterThan(0)
  })

  it('asks a question and adds the answer cell', async () => {
    let sent = null
    mockApi({
      '/api/datasets': [SALES], '/api/llm/status': LLM, [`/api/datasets/${SALES.id}/cells`]: [],
      'POST /api/ask': (o) => { sent = JSON.parse(o.body); return { ...TREND, question: sent.question } },
    })
    renderApp()
    const box = await screen.findByLabelText('Your question')
    fireEvent.change(box, { target: { value: 'Monthly sale trend dikhao' } })
    fireEvent.keyDown(box, { key: 'Enter' })
    await waitFor(() => expect(sent).toMatchObject({ dataset_id: SALES.id, question: 'Monthly sale trend dikhao' }))
    expect(await screen.findByText(/Revenue went from/)).toBeInTheDocument()
  })

  it('switches between light and dark mode', async () => {
    mockApi({ '/api/datasets': [], '/api/samples': SAMPLES, '/api/llm/status': LLM })
    renderApp()
    fireEvent.click(await screen.findByRole('button', { name: 'Switch to dark mode' }))
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe('dark'))
    expect(localStorage.getItem('ib-theme')).toBe('dark')
  })
})
