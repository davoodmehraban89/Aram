import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { PreflightResult } from '../api/types'
import ApprovalPanel from './ApprovalPanel'

vi.mock('../api/client', () => ({
  api: { preflight: vi.fn(), approve: vi.fn() },
}))

import { api } from '../api/client'

const control = (code: string, extra: Partial<PreflightResult['controls'][0]> = {}) => ({
  code,
  severity: 'ERROR',
  passed: true,
  ran: true,
  message_fa: 'قبول',
  ...extra,
})

const result: PreflightResult = {
  year: 1404,
  can_approve: false,
  controls: [
    ...Array.from({ length: 12 }, (_, i) => control(`C-${String(i + 1).padStart(2, '0')}`)),
    control('C-13', { severity: 'INFO', passed: false, ran: false, message_fa: 'اجرا نشد: مبنا نیست' }),
    control('C-14', { severity: 'WARN' }),
    control('C-15', { severity: 'WARN', passed: false, ran: false, message_fa: 'اجرا نشد: ماهیت نیست' }),
  ],
}

describe('ApprovalPanel (R2)', () => {
  beforeEach(() => {
    vi.mocked(api.preflight).mockResolvedValue(result)
  })

  it('shows all fifteen controls', async () => {
    render(<ApprovalPanel yearId={1} />)
    fireEvent.click(screen.getByRole('button', { name: 'اجرای کنترل‌ها' }))
    await waitFor(() => expect(screen.getByText('C-15')).toBeInTheDocument())
    for (let i = 1; i <= 15; i += 1) {
      expect(screen.getByText(`C-${String(i).padStart(2, '0')}`)).toBeInTheDocument()
    }
  })

  it('distinguishes an unrun control from a failed one and reports the block', async () => {
    render(<ApprovalPanel yearId={1} />)
    fireEvent.click(screen.getByRole('button', { name: 'اجرای کنترل‌ها' }))
    await waitFor(() => expect(screen.getAllByText('اجرا نشد').length).toBe(2))
    expect(screen.getByText('اجرا نشد: ماهیت نیست')).toBeInTheDocument()
    expect(screen.getByText('کنترل‌های حیاتی رد یا اجرا نشدند — تصویب مسدود است.')).toBeInTheDocument()
  })
})
