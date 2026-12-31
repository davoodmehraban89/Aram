import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { LedgerBalanceTransfersPage, MappingSourceEntriesPage } from '../api/types'
import PartialTransferPanel from './PartialTransferPanel'

vi.mock('../api/client', () => ({
  api: {
    listMappingSourceEntries: vi.fn(),
    getLedgerBalanceTransfers: vi.fn(),
    createLedgerBalanceTransfer: vi.fn(),
  },
}))

const destinations: MappingSourceEntriesPage = {
  mapping_version_id: 7,
  total: 2,
  offset: 0,
  limit: 100,
  entries: [
    { id: 1, source_row: 2, account_code: '008161', note_number: '12', note_title: 'Origin', subnote_title: 'Origin subnote' },
    { id: 2, source_row: 3, account_code: '009999', note_number: '13', note_title: 'Destination', subnote_title: 'Destination subnote' },
  ],
}
const history: LedgerBalanceTransfersPage = {
  year_id: 1404,
  ledger_source_version_id: 9,
  ledger_balance_id: 15,
  source_row: 3,
  raw_closing_rial: '-1000',
  remaining_rial: '1000',
  allocations: [
    { mapping_entry_id: 1, account_code: '008161', note_number: '12', note_title: 'Origin', subnote_title: 'Origin subnote', balance_rial: '-1000' },
  ],
  transfers: [],
}
const row = {
  id: 15,
  source_row: 3,
  closing: '-1000',
  mapping_source_entry_id: 1,
} as never

describe('PartialTransferPanel', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    vi.stubGlobal('crypto', { randomUUID: () => 'synthetic-request-key' })
    vi.mocked(api.listMappingSourceEntries).mockResolvedValue(destinations)
    vi.mocked(api.getLedgerBalanceTransfers).mockResolvedValue(history)
    vi.mocked(api.createLedgerBalanceTransfer).mockResolvedValue({
      transfer_id: 1,
      request_key: 'synthetic-request-key',
      amount_rial: '300',
      origin_mapping_entry_id: 1,
      origin_delta_rial: '300',
      destination_mapping_entry_id: 2,
      destination_delta_rial: '-300',
      reason: 'reclassify',
      evidence: 'voucher-01',
      actor_user_id: 1,
      created_at: null,
      replayed: false,
      raw_closing_rial: '-1000',
      remaining_rial: '700',
      allocations: [
        { mapping_entry_id: 1, account_code: '008161', note_number: '12', note_title: 'Origin', subnote_title: 'Origin subnote', balance_rial: '-700' },
        { mapping_entry_id: 2, account_code: '009999', note_number: '13', note_title: 'Destination', subnote_title: 'Destination subnote', balance_rial: '-300' },
      ],
    })
  })

  it('shows exact free balance and submits a documented two-sided 300-rial transfer', async () => {
    render(<PartialTransferPanel yearId={1404} versionId={9} mappingVersionId={7} row={row} />)
    fireEvent.click(screen.getByRole('button', { name: 'انتقال بخشی از مانده' }))
    expect(await screen.findByText(/مانده آزاد/)).toHaveTextContent('۱٬۰۰۰')
    fireEvent.change(await screen.findByLabelText('مقصد انتقال'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('مبلغ انتقال به ریال'), { target: { value: '300' } })
    fireEvent.change(screen.getByLabelText('دلیل انتقال'), { target: { value: 'reclassify' } })
    fireEvent.change(screen.getByLabelText('مستند / شماره سند'), { target: { value: 'voucher-01' } })
    fireEvent.click(screen.getByRole('button', { name: 'ثبت انتقال دوطرفه' }))
    await waitFor(() => expect(api.createLedgerBalanceTransfer).toHaveBeenCalledWith(
      1404,
      9,
      15,
      {
        destination_mapping_entry_id: 2,
        amount_rial: '300',
        request_key: 'synthetic-request-key',
        reason: 'reclassify',
        evidence: 'voucher-01',
      },
    ))
    expect(await screen.findByText(/انتقال با موفقیت ثبت شد/)).toBeInTheDocument()
  })
})


  it('searches the exact mapping version and handles an unavailable destination search', async () => {
    vi.mocked(api.listMappingSourceEntries)
      .mockResolvedValueOnce(destinations)
      .mockRejectedValueOnce(new Error('search unavailable'))
    render(<PartialTransferPanel yearId={1404} versionId={9} mappingVersionId={7} row={row} />)
    fireEvent.click(screen.getByRole('button', { name: 'انتقال بخشی از مانده' }))
    await screen.findByLabelText('مقصد انتقال')
    fireEvent.change(screen.getByLabelText('جستجوی مقصد'), { target: { value: '009999' } })
    fireEvent.click(screen.getByRole('button', { name: 'جستجوی مقصدها' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('search unavailable')
    expect(api.listMappingSourceEntries).toHaveBeenLastCalledWith(1404, 7, '009999', 0, 100)
  })

  it('blocks an overdrawn amount and reports a rejected transfer request', async () => {
    vi.mocked(api.createLedgerBalanceTransfer).mockRejectedValueOnce(new Error('transfer rejected'))
    render(<PartialTransferPanel yearId={1404} versionId={9} mappingVersionId={7} row={row} />)
    fireEvent.click(screen.getByRole('button', { name: 'انتقال بخشی از مانده' }))
    await screen.findByLabelText('مقصد انتقال')
    fireEvent.change(screen.getByLabelText('مقصد انتقال'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('مبلغ انتقال به ریال'), { target: { value: '1001' } })
    fireEvent.change(screen.getByLabelText('دلیل انتقال'), { target: { value: 'reclassify' } })
    fireEvent.change(screen.getByLabelText('مستند / شماره سند'), { target: { value: 'voucher-02' } })
    expect(screen.getByText('مبلغ از مانده آزاد بیشتر است.')).toBeInTheDocument()
    expect(screen.getAllByRole('alert')).toHaveLength(1)
    const transferForm = screen.getByRole('button', { name: 'ثبت انتقال دوطرفه' }).closest('form')
    expect(transferForm).not.toBeNull()
    fireEvent.submit(transferForm!)
    expect(screen.getAllByRole('alert')).toHaveLength(1)
    expect(screen.getByRole('alert')).toHaveTextContent('مبلغ از مانده آزاد بیشتر است.')

    fireEvent.change(screen.getByLabelText('مبلغ انتقال به ریال'), { target: { value: '300' } })
    fireEvent.click(screen.getByRole('button', { name: 'ثبت انتقال دوطرفه' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('transfer rejected')
  })
