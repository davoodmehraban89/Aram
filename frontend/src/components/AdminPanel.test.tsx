import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AdminPanel from './AdminPanel'

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return {
    ...actual,
    api: {
      auditVerify: vi.fn(),
      lockYear: vi.fn(),
      requestReopen: vi.fn(),
      approveReopen: vi.fn(),
      reopenYear: vi.fn(),
      backup: vi.fn(),
      verifyBackup: vi.fn(),
    },
  }
})

import { api, ApiError } from '../api/client'

describe('AdminPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('reports a healthy audit chain', async () => {
    vi.mocked(api.auditVerify).mockResolvedValue({ chain_valid: true })
    render(<AdminPanel yearId={1} />)
    fireEvent.click(screen.getByRole('button', { name: 'بررسی زنجیرهٔ ممیزی' }))
    expect(await screen.findByText('زنجیرهٔ ممیزی سالم است.')).toBeInTheDocument()
  })

  it('reports a tampered audit chain', async () => {
    vi.mocked(api.auditVerify).mockResolvedValue({ chain_valid: false })
    render(<AdminPanel yearId={1} />)
    fireEvent.click(screen.getByRole('button', { name: 'بررسی زنجیرهٔ ممیزی' }))
    expect(await screen.findByText('زنجیرهٔ ممیزی مخدوش است!')).toBeInTheDocument()
  })

  it('locks the year and shows the returned status', async () => {
    vi.mocked(api.lockYear).mockResolvedValue({ year_id: 1, status: 'Locked' })
    render(<AdminPanel yearId={1} />)
    fireEvent.click(screen.getByRole('button', { name: 'قفل سال' }))
    expect(await screen.findByText('سال قفل شد: Locked')).toBeInTheDocument()
    expect(api.lockYear).toHaveBeenCalledWith(1)
  })

  it('requests a reopen only after a reason is typed, then approves and reopens', async () => {
    vi.mocked(api.requestReopen).mockResolvedValue({ request_id: 5, status: 'Pending' })
    vi.mocked(api.approveReopen).mockResolvedValue({ request_id: 5, status: 'Approved' })
    vi.mocked(api.reopenYear).mockResolvedValue({ year_id: 1, status: 'Draft' })
    render(<AdminPanel yearId={1} />)

    const approveBtn = screen.getByRole('button', { name: 'تصویب و بازگشایی' })
    const requestBtn = screen.getByRole('button', { name: 'درخواست بازگشایی' })
    expect(requestBtn).toBeDisabled()
    expect(approveBtn).toBeDisabled()

    fireEvent.change(screen.getByLabelText('دلیل بازگشایی'), { target: { value: 'اصلاح نگاشت' } })
    expect(requestBtn).not.toBeDisabled()
    fireEvent.click(requestBtn)
    expect(await screen.findByText('درخواست بازگشایی ثبت شد (5).')).toBeInTheDocument()
    expect(api.requestReopen).toHaveBeenCalledWith(1, 'اصلاح نگاشت')

    await waitFor(() => expect(approveBtn).not.toBeDisabled())
    fireEvent.click(approveBtn)
    expect(await screen.findByText('سال بازگشایی شد: Draft')).toBeInTheDocument()
    expect(api.approveReopen).toHaveBeenCalledWith(5)
    expect(api.reopenYear).toHaveBeenCalledWith(1)
  })

  it('creates a backup once a destination is given', async () => {
    vi.mocked(api.backup).mockResolvedValue({ dest: '/tmp/b', manifest: { audit_chain_valid: true } })
    render(<AdminPanel yearId={1} />)
    const backupBtn = screen.getByRole('button', { name: 'پشتیبان‌گیری' })
    expect(backupBtn).toBeDisabled()
    fireEvent.change(screen.getByLabelText('مسیر پشتیبان'), { target: { value: '/tmp/b' } })
    fireEvent.click(backupBtn)
    expect(await screen.findByText('پشتیبان ساخته شد (زنجیرهٔ ممیزی: سالم).')).toBeInTheDocument()
    expect(api.backup).toHaveBeenCalledWith('/tmp/b')
  })

  it('verifies a backup and reports file and audit counts', async () => {
    vi.mocked(api.verifyBackup).mockResolvedValue({ valid: true, source_files: 3, audit_entries: 10 })
    render(<AdminPanel yearId={1} />)
    fireEvent.change(screen.getByLabelText('مسیر پشتیبان'), { target: { value: '/tmp/b' } })
    fireEvent.click(screen.getByRole('button', { name: 'بررسی پشتیبان' }))
    expect(await screen.findByText('پشتیبان سالم است (3 فایل، 10 ممیزی).')).toBeInTheDocument()
  })

  it('surfaces an ApiError message from a failed action', async () => {
    vi.mocked(api.auditVerify).mockRejectedValue(new ApiError(403, 'دسترسی ندارید'))
    render(<AdminPanel yearId={1} />)
    fireEvent.click(screen.getByRole('button', { name: 'بررسی زنجیرهٔ ممیزی' }))
    expect(await screen.findByText('دسترسی ندارید')).toBeInTheDocument()
  })

  it('surfaces a non-ApiError as a string', async () => {
    vi.mocked(api.lockYear).mockRejectedValue(new Error('network down'))
    render(<AdminPanel yearId={1} />)
    fireEvent.click(screen.getByRole('button', { name: 'قفل سال' }))
    expect(await screen.findByText('Error: network down')).toBeInTheDocument()
  })
})
