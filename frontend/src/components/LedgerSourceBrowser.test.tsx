import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { LedgerSourceRowsPage } from '../api/types'
import LedgerSourceBrowser from './LedgerSourceBrowser'

vi.mock('../api/client', () => ({ api: { listLedgerSourceRows: vi.fn() } }))

const page: LedgerSourceRowsPage = {
  version_id: 9, mapping_version_id: 7, source_document_id: 10, filename: 'synthetic.xlsx',
  file_sha256: 'a'.repeat(64), total: 51, offset: 0, limit: 50,
  rows: [{
    id: 15, source_row: 3, source_sheet: 'Source', account_code: '008161',
    account_full_code: '07008161', account_name: 'Synthetic', detail_codes: ['01', '', '', '004'],
    opening: '0', debit: '100', credit: '0', closing: '100', mapping_status: 'ambiguous',
    mapping_source_entry_id: null,
    candidates: [
      { id: 1, source_row: 2, note_number: '12', note_title: 'First destination', subnote_title: 'First subnote' },
      { id: 2, source_row: 3, note_number: '13', note_title: 'Second destination', subnote_title: 'Second subnote' },
    ],
  }],
}

describe('LedgerSourceBrowser', () => {
  beforeEach(() => { vi.resetAllMocks() })

  it('shows one ambiguous balance, both candidates, and server-side filters and pages', async () => {
    vi.mocked(api.listLedgerSourceRows).mockResolvedValue(page)
    render(<LedgerSourceBrowser yearId={1404} versionId={9} />)
    expect(await screen.findByText(/First destination/)).toBeInTheDocument()
    expect(screen.getByText(/Second subnote/)).toBeInTheDocument()
    expect(screen.getByText(/synthetic.xlsx/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'صفحه قبل' })).toBeDisabled()
    vi.mocked(api.listLedgerSourceRows).mockResolvedValueOnce({ ...page, offset: 50, rows: [] })
    fireEvent.click(screen.getByRole('button', { name: 'صفحه بعد' }))
    expect(await screen.findByText('ردیفی با این فیلتر پیدا نشد.')).toBeInTheDocument()
    expect(api.listLedgerSourceRows).toHaveBeenLastCalledWith(1404, 9, '', '', 50)
    fireEvent.click(screen.getByRole('button', { name: 'صفحه قبل' }))
    await screen.findByText(/First destination/)
    fireEvent.change(screen.getByLabelText('کد حساب'), { target: { value: '008161' } })
    fireEvent.change(screen.getByLabelText('وضعیت نگاشت'), { target: { value: 'ambiguous' } })
    fireEvent.click(screen.getByRole('button', { name: 'جستجوی دفتر' }))
    await waitFor(() => expect(api.listLedgerSourceRows).toHaveBeenLastCalledWith(1404, 9, '008161', 'ambiguous', 0))
  })

  it('shows failures and does not render another version’s stale response', async () => {
    vi.mocked(api.listLedgerSourceRows).mockRejectedValueOnce(new Error('read failed'))
    render(<LedgerSourceBrowser yearId={1404} versionId={9} />)
    expect(await screen.findByRole('alert')).toHaveTextContent('read failed')
    expect(screen.queryByText(/First destination/)).not.toBeInTheDocument()
  })
})
