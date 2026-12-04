import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { LedgerImportResult } from '../api/types'
import LedgerUpload from './LedgerUpload'

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return { ...actual, api: { uploadLedger: vi.fn() } }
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
  })

  it('uploads the chosen file and reports the imported rows', async () => {
    vi.mocked(api.uploadLedger).mockResolvedValue(result)
    const onImported = vi.fn()
    const { container } = render(<LedgerUpload yearId={1} onImported={onImported} />)
    const input = container.querySelector('input[type="file"]') as HTMLInputElement
    const file = new File(['x'], 'ledger.xlsx', { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: 'درون‌ریزی' }))

    expect(await screen.findByText(/درون‌ریزی شد/)).toBeInTheDocument()
    expect(api.uploadLedger).toHaveBeenCalledWith(1, file)
    expect(onImported).toHaveBeenCalledWith(result)
    await waitFor(() => expect(screen.getByRole('button', { name: 'درون‌ریزی' })).not.toBeDisabled())
  })

  it('does nothing when no file is selected', () => {
    const onImported = vi.fn()
    render(<LedgerUpload yearId={1} onImported={onImported} />)
    fireEvent.click(screen.getByRole('button', { name: 'درون‌ریزی' }))
    expect(api.uploadLedger).not.toHaveBeenCalled()
    expect(onImported).not.toHaveBeenCalled()
  })

  it('shows the backend error and does not call onImported on failure', async () => {
    vi.mocked(api.uploadLedger).mockRejectedValue(new ApiError(422, 'سال یافت نشد'))
    const onImported = vi.fn()
    const { container } = render(<LedgerUpload yearId={1} onImported={onImported} />)
    const input = container.querySelector('input[type="file"]') as HTMLInputElement
    fireEvent.change(input, { target: { files: [new File(['x'], 'l.xlsx')] } })
    fireEvent.click(screen.getByRole('button', { name: 'درون‌ریزی' }))
    expect(await screen.findByText('سال یافت نشد')).toBeInTheDocument()
    expect(onImported).not.toHaveBeenCalled()
  })
})
