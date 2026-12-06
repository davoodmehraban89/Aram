import { render, screen, waitFor } from '@testing-library/react'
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
