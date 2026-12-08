import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { LedgerImportResult } from '../api/types'
import LedgerUpload from './LedgerUpload'

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return { ...actual, api: { uploadLedgerStrict: vi.fn(), previewLedger: vi.fn().mockResolvedValue({ can_import: true, rows_for_year: 1, errors: [], rows: [] }), downloadLedger: vi.fn() } }
})

import { api, ApiError } from '../api/client'

const result: LedgerImportResult = {
  source_document_id: 1,
  file_hash: 'abc',
  import_version: 2,
  accounts_imported: 120,
  rows_for_year: 131280,
}

describe('LedgerUpload', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.previewLedger).mockResolvedValue({ can_import: true, rows_for_year: 1, errors: [], rows: [] })
  })

  it('uploads the chosen file and reports the imported rows', async () => {
    vi.mocked(api.uploadLedgerStrict).mockResolvedValue(result)
    const onImported = vi.fn()
    const { container } = render(<LedgerUpload yearId={1} onImported={onImported} />)
    const input = container.querySelector('input[type="file"]') as HTMLInputElement
    const file = new File(['x'], 'ledger.xlsx', { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش دفتر' }))
    await screen.findByText(/آمادهٔ ثبت/)
    fireEvent.click(screen.getByRole('button', { name: 'درون‌ریزی' }))

    expect(await screen.findByText(/درون‌ریزی شد/)).toBeInTheDocument()
    expect(api.uploadLedgerStrict).toHaveBeenCalledWith(1, file)
    expect(onImported).toHaveBeenCalledWith(result)
    await waitFor(() => expect(screen.getByRole('button', { name: 'درون‌ریزی' })).not.toBeDisabled())
  })

  it('does nothing when no file is selected', () => {
    const onImported = vi.fn()
    render(<LedgerUpload yearId={1} onImported={onImported} />)
    fireEvent.click(screen.getByRole('button', { name: 'درون‌ریزی' }))
    expect(api.uploadLedgerStrict).not.toHaveBeenCalled()
    expect(onImported).not.toHaveBeenCalled()
  })

  it('shows the backend error and does not call onImported on failure', async () => {
    vi.mocked(api.uploadLedgerStrict).mockRejectedValue(new ApiError(422, 'سال یافت نشد'))
    const onImported = vi.fn()
    const { container } = render(<LedgerUpload yearId={1} onImported={onImported} />)
    const input = container.querySelector('input[type="file"]') as HTMLInputElement
    fireEvent.change(input, { target: { files: [new File(['x'], 'l.xlsx')] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش دفتر' }))
    await screen.findByText(/آمادهٔ ثبت/)
    fireEvent.click(screen.getByRole('button', { name: 'درون‌ریزی' }))
    expect(await screen.findByText('سال یافت نشد')).toBeInTheDocument()
    expect(onImported).not.toHaveBeenCalled()
  })
})


it('downloads both templates and reports a download failure', async () => {
  vi.mocked(api.downloadLedger).mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error('download failed'))
  render(<LedgerUpload yearId={7} onImported={vi.fn()} />)
  fireEvent.click(screen.getByText('دانلود قالب خالی دفتر'))
  await waitFor(() => expect(api.downloadLedger).toHaveBeenCalledWith(7, false))
  await waitFor(() => expect(screen.getByText('دانلود نمونهٔ مصنوعی دفتر')).not.toBeDisabled())
  fireEvent.click(screen.getByText('دانلود نمونهٔ مصنوعی دفتر'))
  expect(await screen.findByText('download failed')).toBeInTheDocument()
  expect(api.downloadLedger).toHaveBeenCalledWith(7, true)
})

it('shows row diagnostics, blocks invalid import and clears stale preview on year change', async () => {
  vi.mocked(api.previewLedger).mockResolvedValue({ can_import: false, rows_for_year: 1, errors: [{row: 4, reason: 'bad money'}], rows: [{row: 3, account: '111101', name: 'Synthetic', closing: '9007199254740993'}] })
  const {rerender} = render(<LedgerUpload yearId={1} onImported={vi.fn()} />)
  fireEvent.change(screen.getByLabelText('فایل دفتر کل'), {target: {files: [new File(['x'], 'bad.xlsx')]}})
  fireEvent.click(screen.getByText('پیش‌نمایش دفتر'))
  expect(await screen.findByText(/bad money/)).toBeInTheDocument()
  expect(screen.getByText('9007199254740993')).toBeInTheDocument()
  expect(screen.getByText('درون‌ریزی')).toBeDisabled()
  rerender(<LedgerUpload yearId={2} onImported={vi.fn()} />)
  expect(screen.queryByText(/bad money/)).not.toBeInTheDocument()
})

it('handles preview failures without permitting writes', async () => {
  vi.mocked(api.previewLedger).mockRejectedValueOnce(new ApiError(422, 'invalid workbook'))
  render(<LedgerUpload yearId={1} onImported={vi.fn()} />)
  fireEvent.click(screen.getByText('پیش‌نمایش دفتر'))
  expect(api.previewLedger).not.toHaveBeenCalled()
  fireEvent.change(screen.getByLabelText('فایل دفتر کل'), {target: {files: [new File(['x'], 'bad.xlsx')]}})
  fireEvent.click(screen.getByText('پیش‌نمایش دفتر'))
  expect(await screen.findByText('invalid workbook')).toBeInTheDocument()
  expect(screen.getByText('درون‌ریزی')).toBeDisabled()
})
