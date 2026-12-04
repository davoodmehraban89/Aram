import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ApprovalPanel from './ApprovalPanel'

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return { ...actual, api: { preflight: vi.fn(), approve: vi.fn() } }
})

import { api, ApiError } from '../api/client'

describe('ApprovalPanel — approval flow', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('approves the year successfully', async () => {
    vi.mocked(api.approve).mockResolvedValue({ approved: true, status: 'Approved' })
    render(<ApprovalPanel yearId={1} />)
    fireEvent.click(screen.getByRole('button', { name: 'تصویب سال' }))
    expect(await screen.findByText('سال تصویب شد.')).toBeInTheDocument()
    expect(api.approve).toHaveBeenCalledWith(1)
  })

  it('lists the blocking controls when approval is refused', async () => {
    vi.mocked(api.approve).mockResolvedValue({ approved: false, blocking: [{ code: 'C-01', message_fa: 'تراز نیست' }] })
    render(<ApprovalPanel yearId={1} />)
    fireEvent.click(screen.getByRole('button', { name: 'تصویب سال' }))
    expect(await screen.findByText('تصویب مسدود شد:')).toBeInTheDocument()
    expect(screen.getByText('C-01: تراز نیست')).toBeInTheDocument()
  })

  it('surfaces an ApiError from a failed approval', async () => {
    vi.mocked(api.approve).mockRejectedValue(new ApiError(409, 'سال قفل است'))
    render(<ApprovalPanel yearId={1} />)
    fireEvent.click(screen.getByRole('button', { name: 'تصویب سال' }))
    expect(await screen.findByText('سال قفل است')).toBeInTheDocument()
  })

  it('surfaces an ApiError from a failed preflight', async () => {
    vi.mocked(api.preflight).mockRejectedValue(new ApiError(403, 'دسترسی ندارید'))
    render(<ApprovalPanel yearId={1} />)
    fireEvent.click(screen.getByRole('button', { name: 'اجرای کنترل‌ها' }))
    expect(await screen.findByText('دسترسی ندارید')).toBeInTheDocument()
  })

  it('shows the all-pass message when every critical control passed', async () => {
    vi.mocked(api.preflight).mockResolvedValue({
      year: 1404,
      can_approve: true,
      controls: [{ code: 'C-01', severity: 'ERROR', passed: true, ran: true, message_fa: 'قبول' }],
    })
    render(<ApprovalPanel yearId={1} />)
    fireEvent.click(screen.getByRole('button', { name: 'اجرای کنترل‌ها' }))
    expect(await screen.findByText('همهٔ کنترل‌های حیاتی اجرا و قبول شدند.')).toBeInTheDocument()
  })
})
