import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AnalysisResult } from '../api/types'
import AnalysisPanel from './AnalysisPanel'

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return { ...actual, api: { analysis: vi.fn() } }
})

import { api, ApiError } from '../api/client'

const unavailable: AnalysisResult = {
  year_id: 1,
  views: [
    {
      key: 'cashflow',
      available: false,
      reason: 'cash-flow lines and opening cash are documented inputs; none supplied',
      identity_ok: null,
      payload: {},
    },
    {
      key: 'equity',
      available: false,
      reason: 'equity opening balances are documented inputs; none supplied',
      identity_ok: null,
      payload: {},
    },
  ],
}

const assembled: AnalysisResult = {
  year_id: 1,
  views: [
    {
      key: 'cashflow',
      available: true,
      reason: '',
      identity_ok: true,
      payload: { net_operating: 100, net_investing: -20, net_financing: 0, net_change: 80, closing_cash: 180 },
    },
    {
      key: 'equity',
      available: true,
      reason: '',
      identity_ok: true,
      payload: {
        rows: [
          { label: 'افتتاحیه', balances: { capital: 100 }, total: 100 },
          { label: 'سود دوره', balances: { capital: 100, retained: 20 }, total: 120 },
        ],
      },
    },
  ],
}

describe('AnalysisPanel', () => {
  beforeEach(() => vi.mocked(api.analysis).mockReset())

  it('shows the documented-inputs reason instead of invented zeros', async () => {
    vi.mocked(api.analysis).mockResolvedValue(unavailable)
    render(<AnalysisPanel yearId={1} refreshKey={0} />)
    await waitFor(() => expect(screen.getByText('صورت جریان‌های نقدی')).toBeInTheDocument())
    expect(screen.getAllByText(/documented inputs/)).toHaveLength(2)
  })

  it('renders assembled cash-flow and equity figures with the identity verdict', async () => {
    vi.mocked(api.analysis).mockResolvedValue(assembled)
    render(<AnalysisPanel yearId={1} refreshKey={0} />)
    await waitFor(() => expect(screen.getByText(/خالص عملیاتی/)).toBeInTheDocument())
    expect(screen.getAllByText('کنترل جمع‌بندی برقرار است')).toHaveLength(2)
    expect(screen.getByText('افتتاحیه')).toBeInTheDocument()
    expect(screen.getByText('سود دوره')).toBeInTheDocument()
  })

  it('surfaces an API error', async () => {
    vi.mocked(api.analysis).mockImplementationOnce(() => Promise.reject(new ApiError(500, 'boom')))
    render(<AnalysisPanel yearId={1} refreshKey={0} />)
    await waitFor(() => expect(screen.getByText('boom')).toBeInTheDocument())
  })
})

  it('marks a failed identity check and falls back for an unevaluated verdict', async () => {
    vi.mocked(api.analysis).mockResolvedValue({
      year_id: 1,
      views: [
        {
          key: 'cashflow',
          available: true,
          reason: '',
          identity_ok: false,
          payload: { net_operating: 1, net_investing: 0, net_financing: 0, net_change: 1, closing_cash: 1 },
        },
        { key: 'equity', available: true, reason: '', identity_ok: null, payload: {} },
      ],
    })
    render(<AnalysisPanel yearId={1} refreshKey={0} />)
    await waitFor(() => expect(screen.getByText('کنترل جمع‌بندی برقرار نیست')).toBeInTheDocument())
    expect(screen.getByText('کنترل جمع‌بندی ارزیابی نشده')).toBeInTheDocument()
  })

  it('falls back to the raw key label and an empty equity table', async () => {
    vi.mocked(api.analysis).mockResolvedValue({
      year_id: 1,
      views: [{ key: 'other', available: true, reason: '', identity_ok: true, payload: {} }],
    })
    render(<AnalysisPanel yearId={1} refreshKey={0} />)
    await waitFor(() => expect(screen.getByText('other')).toBeInTheDocument())
    expect(screen.getByText('کنترل جمع‌بندی برقرار است')).toBeInTheDocument()
  })

  it('stringifies a non-ApiError failure', async () => {
    vi.mocked(api.analysis).mockImplementationOnce(() => Promise.reject(new Error('network')))
    render(<AnalysisPanel yearId={1} refreshKey={0} />)
    await waitFor(() => expect(screen.getByText(/Error: network/)).toBeInTheDocument())
  })

  it('renders zero-safe placeholders when a payload field is absent', async () => {
    vi.mocked(api.analysis).mockResolvedValue({
      year_id: 1,
      views: [{ key: 'cashflow', available: true, reason: '', identity_ok: true, payload: {} }],
    })
    render(<AnalysisPanel yearId={1} refreshKey={0} />)
    await waitFor(() => expect(screen.getByText(/خالص عملیاتی/)).toBeInTheDocument())
    expect(screen.getByText(/موجودی نقد پایان دوره/)).toBeInTheDocument()
  })

  it('renders an empty equity table when no rows are supplied', async () => {
    vi.mocked(api.analysis).mockResolvedValue({
      year_id: 1,
      views: [{ key: 'equity', available: true, reason: '', identity_ok: true, payload: {} }],
    })
    render(<AnalysisPanel yearId={1} refreshKey={0} />)
    await waitFor(() => expect(screen.getByText('تغییرات حقوق مالکانه')).toBeInTheDocument())
    expect(screen.getByText('شرح')).toBeInTheDocument()
  })

  it('toggles the demo window and labels its provenance', async () => {
    vi.mocked(api.analysis).mockResolvedValue({ year_id: 1, views: [] })
    render(<AnalysisPanel yearId={1} refreshKey={0} />)
    await waitFor(() => expect(api.analysis).toHaveBeenCalledWith(1, 'cashflow,equity', false))
    fireEvent.click(screen.getByRole('button', { name: 'نمای نمایشی یادداشت‌های مالک' }))
    await waitFor(() =>
      expect(vi.mocked(api.analysis).mock.calls.at(-1)?.[2]).toBe(true),
    )
    expect(screen.getByText(/TEST\/DEMO/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'بازگشت به نمای واقعی' }))
    await waitFor(() => expect(vi.mocked(api.analysis).mock.calls.at(-1)?.[2]).toBe(false))
  })

  it('shows owner-gated figures and refuses to call them an official basis', async () => {
    vi.mocked(api.analysis).mockResolvedValue({
      year_id: 1,
      views: [
        {
          key: 'risk',
          available: true,
          reason: '',
          identity_ok: null,
          payload: { liquidity_total_mr: 784489608, credit_total_mr: 1570671, provenance: 'demo' },
        },
      ],
    })
    render(<AnalysisPanel yearId={1} refreshKey={0} />)
    await waitFor(() => expect(screen.getByText('ریسک نقدینگی و اعتباری')).toBeInTheDocument())
    expect(screen.getByText(/جمع سررسید بدهی/)).toBeInTheDocument()
    expect(screen.getByText('این اعداد مبنای سند رسمی نیستند')).toBeInTheDocument()
  })
