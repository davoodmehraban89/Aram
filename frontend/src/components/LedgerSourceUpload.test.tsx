import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  LedgerSourcePreview,
  LedgerSourceVersionResult,
  MappingSourceVersionResult,
} from '../api/types'
import LedgerSourceUpload from './LedgerSourceUpload'

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return {
    ...actual,
    api: {
      previewLedgerSource: vi.fn(),
      confirmLedgerSource: vi.fn(),
      listMappingSourceVersions: vi.fn().mockResolvedValue([]),
      listLedgerSourceVersions: vi.fn().mockResolvedValue([]),
      listLedgerSourceRows: vi.fn(),
    },
  }
})

import { api } from '../api/client'

const mappingVersion: MappingSourceVersionResult = {
  mapping_version_id: 7,
  version: 1,
  source_document_id: 8,
  file_sha256: 'a'.repeat(64),
  filename: 'mapping_1404.xlsx',
  row_count: 497,
  column_count: 18,
  replayed: false,
}

const preview: LedgerSourcePreview = {
  preview_id: 'ledger-preview-1',
  file_sha256: 'b'.repeat(64),
  filename: 'source_1404.xlsx',
  mapping_version_id: 7,
  mapping_version: 1,
  parser_version: '1404-source-v1',
  fingerprint: 'c'.repeat(64),
  target_row_count: 2,
  importable_row_count: 1,
  skipped_row_count: 1,
  comparative_row_count: 1,
  comparative_skipped_row_count: 0,
  invalid_year_row_count: 0,
  mapping_counts: { matched: 1, incomplete: 0, unmatched: 0, ambiguous: 0 },
  extension_cell_count: 1,
  formula_cell_count: 1,
  issue_rows: [{ source_row: 5, issues: [{ column: 'K', reason: 'نام حساب خالی است' }] }],
  extension_samples: [{ source_row: 3, column: 'AA', value: 'extra', formula: null }],
  formula_samples: [{
    source_row: 3,
    column: 'Z',
    formula: 'SUM(T3:T4)',
    cached_value: '9007199254740990',
    formula_type: null,
    shared_index: null,
    reference: null,
  }],
  sample_rows: [{
    source_row: 3,
    account_code: '008161',
    account_name: 'حساب آزمایشی',
    general_code: '07',
    detail_codes: ['01', '002', '03', '004'],
    detail_names: ['اول', 'دوم', 'سوم', 'چهارم'],
    cap_class: 'جاری',
    amounts: { Debit: '9007199254740993', CLOSING: '9007199254740990' },
    mapping: {
      status: 'matched',
      candidate_ids: [12],
      candidate_source_rows: [2],
      note_number: '12',
      note_title: 'عنوان',
      subnote_title: 'شرح فرعی',
    },
  }],
  requires_acknowledgement: true,
  can_confirm: true,
}

const receipt: LedgerSourceVersionResult = {
  ledger_source_version_id: 9,
  version: 1,
  source_document_id: 10,
  file_sha256: 'b'.repeat(64),
  filename: 'source_1404.xlsx',
  row_count: 1,
  comparative_row_count: 1,
  skipped_row_count: 1,
  mapping_counts: { matched: 1, incomplete: 0, unmatched: 0, ambiguous: 0 },
  extension_cell_count: 1,
  formula_cell_count: 1,
  receipt_id: 11,
  replayed: false,
}

describe('LedgerSourceUpload', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.listMappingSourceVersions).mockResolvedValue([mappingVersion])
    vi.mocked(api.listLedgerSourceVersions).mockResolvedValue([])
    vi.mocked(api.previewLedgerSource).mockResolvedValue(preview)
    vi.mocked(api.confirmLedgerSource).mockResolvedValue(receipt)
  })

  it('reloads mapping versions after the mapping source is confirmed', async () => {
    vi.mocked(api.listMappingSourceVersions)
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([mappingVersion])
    const onImported = vi.fn()
    const { rerender } = render(
      <LedgerSourceUpload yearId={1404} refreshKey={0} onImported={onImported} />,
    )
    await waitFor(() =>
      expect(screen.getByLabelText('نسخه نگاشت مبنای ورود دفتر')).toHaveValue(''),
    )
    rerender(
      <LedgerSourceUpload yearId={1404} refreshKey={1} onImported={onImported} />,
    )
    await waitFor(() =>
      expect(screen.getByLabelText('نسخه نگاشت مبنای ورود دفتر')).toHaveValue('7'),
    )
    expect(api.listMappingSourceVersions).toHaveBeenCalledTimes(2)
  })

  it('previews the original workbook and requires warning acknowledgement before exact confirmation', async () => {
    const onImported = vi.fn()
    render(<LedgerSourceUpload yearId={1404} onImported={onImported} />)
    await waitFor(() => expect(screen.getByLabelText('نسخه نگاشت مبنای ورود دفتر')).toHaveValue('7'))
    const input = screen.getByLabelText('فایل اصلی دفتر ۱۴۰۴') as HTMLInputElement
    const file = new File(['original-xlsx-bytes'], 'source_1404.xlsx')
    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش کل دفتر' }))

    expect(await screen.findByLabelText('نتیجه پیش‌نمایش دفتر ۱۴۰۴')).toBeInTheDocument()
    expect(api.previewLedgerSource).toHaveBeenCalledWith(1404, 7, file)
    expect(screen.getByText('۹٬۰۰۷٬۱۹۹٬۲۵۴٬۷۴۰٬۹۹۳')).toBeInTheDocument()
    expect(screen.getByText('SUM(T3:T4)')).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: 'زیریادداشت' })).toBeInTheDocument()
    expect(screen.getByText('شرح فرعی', { exact: true })).toBeInTheDocument()
    expect(screen.getByRole('checkbox')).toHaveAccessibleName(/نگاشت‌های ناقص/)
    const confirmButton = screen.getByRole('button', { name: 'تأیید و ثبت نسخه دفتر' })
    expect(confirmButton).toBeDisabled()

    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(confirmButton)
    expect(await screen.findByText(/نسخه دفتر ۱/)).toBeInTheDocument()
    expect(api.confirmLedgerSource).toHaveBeenCalledWith(
      1404,
      file,
      'ledger-preview-1',
      'b'.repeat(64),
      7,
      expect.any(String),
      true,
    )
    await waitFor(() => expect(onImported).toHaveBeenCalledWith(receipt))
  })

  it('confirms a clean source preview without requiring acknowledgement or showing formula samples', async () => {
    const cleanPreview = {
      ...preview,
      skipped_row_count: 0,
      comparative_row_count: 0,
      extension_cell_count: 0,
      formula_cell_count: 0,
      issue_rows: [],
      extension_samples: [],
      formula_samples: [],
      requires_acknowledgement: false,
    }
    const cleanReceipt = {
      ...receipt,
      skipped_row_count: 0,
      comparative_row_count: 0,
      extension_cell_count: 0,
      formula_cell_count: 0,
    }
    vi.mocked(api.previewLedgerSource).mockResolvedValueOnce(cleanPreview)
    vi.mocked(api.confirmLedgerSource).mockResolvedValueOnce(cleanReceipt)
    const onImported = vi.fn()
    render(<LedgerSourceUpload yearId={1404} onImported={onImported} />)
    await waitFor(() => expect(screen.getByLabelText('نسخه نگاشت مبنای ورود دفتر')).toHaveValue('7'))
    const file = new File(['clean-xlsx'], 'source_1404.xlsx')
    fireEvent.change(screen.getByLabelText('فایل اصلی دفتر ۱۴۰۴'), { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش کل دفتر' }))
    await screen.findByLabelText('نتیجه پیش‌نمایش دفتر ۱۴۰۴')
    expect(screen.queryByText('فرمول‌های حفظ‌شده در ستون‌های اصلی')).not.toBeInTheDocument()
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
    const confirmButton = screen.getByRole('button', { name: 'تأیید و ثبت نسخه دفتر' })
    expect(confirmButton).toBeEnabled()
    fireEvent.click(confirmButton)
    expect(await screen.findByText(/نسخه دفتر ۱/)).toBeInTheDocument()
    expect(api.confirmLedgerSource).toHaveBeenLastCalledWith(
      1404,
      file,
      'ledger-preview-1',
      'b'.repeat(64),
      7,
      expect.any(String),
      false,
    )
    await waitFor(() => expect(onImported).toHaveBeenCalledWith(cleanReceipt))
  })

  it('shows the bounded formula sample notice when the workbook has more formulas than displayed samples', async () => {
    vi.mocked(api.previewLedgerSource).mockResolvedValueOnce({
      ...preview,
      formula_cell_count: 101,
    })
    render(<LedgerSourceUpload yearId={1404} onImported={vi.fn()} />)
    await waitFor(() => expect(screen.getByLabelText('نسخه نگاشت مبنای ورود دفتر')).toHaveValue('7'))
    fireEvent.change(screen.getByLabelText('فایل اصلی دفتر ۱۴۰۴'), {
      target: { files: [new File(['many-formulas'], 'source_1404.xlsx')] },
    })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش کل دفتر' }))
    expect(
      await screen.findByText(/نمونهٔ حداکثر ۱۰۰ فرمول از ۱۰۱ فرمول ثبت شده است/),
    ).toBeInTheDocument()
  })

  it('labels capped diagnostic samples and exposes rejected and unresolved version counts', async () => {
    vi.mocked(api.listLedgerSourceVersions).mockResolvedValueOnce([{
      ...receipt, skipped_row_count: 7,
      mapping_counts: { matched: 1, incomplete: 2, unmatched: 3, ambiguous: 4 },
    }])
    vi.mocked(api.previewLedgerSource).mockResolvedValueOnce({
      ...preview, skipped_row_count: 101, extension_cell_count: 102,
    })
    render(<LedgerSourceUpload yearId={1404} onImported={vi.fn()} />)
    await waitFor(() => expect(screen.getByLabelText('نسخه نگاشت مبنای ورود دفتر')).toHaveValue('7'))
    expect(screen.getByLabelText('نسخه‌های دفتر ثبت‌شده')).toHaveTextContent('خارج از ورود: ۷')
    expect(screen.getByLabelText('نسخه‌های دفتر ثبت‌شده')).toHaveTextContent('ناقص: ۲')
    fireEvent.change(screen.getByLabelText('فایل اصلی دفتر ۱۴۰۴'), {
      target: { files: [new File(['synthetic'], 'source_1404.xlsx')] },
    })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش کل دفتر' }))
    expect(await screen.findByText('نمایش محدود: ۱ از ۱۰۱ ردیف دارای خطا.')).toBeInTheDocument()
    expect(screen.getByText('نمایش محدود: ۱ از ۱۰۲ سلول افزوده.')).toBeInTheDocument()
  })

  it('surfaces a source preview failure without enabling confirmation', async () => {
    vi.mocked(api.previewLedgerSource).mockRejectedValueOnce(new Error('preview unavailable'))
    render(<LedgerSourceUpload yearId={1404} onImported={vi.fn()} />)
    await waitFor(() => expect(screen.getByLabelText('نسخه نگاشت مبنای ورود دفتر')).toHaveValue('7'))
    fireEvent.change(screen.getByLabelText('فایل اصلی دفتر ۱۴۰۴'), {
      target: { files: [new File(['bad-xlsx'], 'source_1404.xlsx')] },
    })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش کل دفتر' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('preview unavailable')
    expect(screen.getByRole('button', { name: 'تأیید و ثبت نسخه دفتر' })).toBeDisabled()
  })

  it('surfaces mapping version loading errors', async () => {
    vi.mocked(api.listMappingSourceVersions).mockRejectedValueOnce(new Error('mapping versions unavailable'))
    render(<LedgerSourceUpload yearId={1404} onImported={vi.fn()} />)
    expect(await screen.findByRole('alert')).toHaveTextContent('mapping versions unavailable')
  })

  it('clears the preview when the selected original file changes', async () => {
    render(<LedgerSourceUpload yearId={1404} onImported={vi.fn()} />)
    await waitFor(() => expect(screen.getByLabelText('نسخه نگاشت مبنای ورود دفتر')).toHaveValue('7'))
    const input = screen.getByLabelText('فایل اصلی دفتر ۱۴۰۴') as HTMLInputElement
    fireEvent.change(input, { target: { files: [new File(['first'], 'source_1404.xlsx')] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش کل دفتر' }))
    await screen.findByLabelText('نتیجه پیش‌نمایش دفتر ۱۴۰۴')

    fireEvent.change(input, { target: { files: [new File(['second'], 'source_1404.xlsx')] } })
    await waitFor(() => {
      expect(screen.queryByLabelText('نتیجه پیش‌نمایش دفتر ۱۴۰۴')).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'تأیید و ثبت نسخه دفتر' })).toBeDisabled()
    })
    expect(api.confirmLedgerSource).not.toHaveBeenCalled()
  })

  it('loads mapping versions for the new year and discards prior preview state', async () => {
    const { rerender } = render(<LedgerSourceUpload yearId={1404} onImported={vi.fn()} />)
    expect(await screen.findByLabelText('نسخه نگاشت مبنای ورود دفتر')).toHaveValue('7')
    rerender(<LedgerSourceUpload yearId={1405} onImported={vi.fn()} />)
    await waitFor(() => expect(api.listMappingSourceVersions).toHaveBeenLastCalledWith(1405))
    expect(screen.queryByLabelText('نتیجه پیش‌نمایش دفتر ۱۴۰۴')).not.toBeInTheDocument()
  })

  it('surfaces confirmation failures and leaves the preview available for retry', async () => {
    vi.mocked(api.previewLedgerSource).mockResolvedValueOnce({ ...preview, can_confirm: true, requires_acknowledgement: false })
    vi.mocked(api.confirmLedgerSource).mockRejectedValueOnce(new Error('confirm unavailable'))
    render(<LedgerSourceUpload yearId={1404} onImported={vi.fn()} />)
    await waitFor(() => expect(screen.getByLabelText('نسخه نگاشت مبنای ورود دفتر')).toHaveValue('7'))
    const file = new File(['source-xlsx'], 'source_1404.xlsx')
    fireEvent.change(screen.getByLabelText('فایل اصلی دفتر ۱۴۰۴'), { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش کل دفتر' }))
    await screen.findByLabelText('نتیجه پیش‌نمایش دفتر ۱۴۰۴')
    const confirmButton = screen.getByRole('button', { name: 'تأیید و ثبت نسخه دفتر' })
    await waitFor(() => expect(confirmButton).toBeEnabled())
    fireEvent.click(confirmButton)
    expect(await screen.findByText('confirm unavailable')).toBeInTheDocument()
    expect(screen.getByLabelText('نتیجه پیش‌نمایش دفتر ۱۴۰۴')).toBeInTheDocument()
    expect(api.confirmLedgerSource).toHaveBeenCalledTimes(1)
  })

  it('clears stale preview and receipt state when the selected mapping version changes', async () => {
    vi.mocked(api.listMappingSourceVersions).mockResolvedValue([
      mappingVersion,
      { ...mappingVersion, mapping_version_id: 8, version: 2 },
    ])
    render(<LedgerSourceUpload yearId={1404} onImported={vi.fn()} />)
    const selector = await screen.findByLabelText('نسخه نگاشت مبنای ورود دفتر')
    expect(selector).toHaveValue('7')
    fireEvent.change(selector, { target: { value: '8' } })
    expect(selector).toHaveValue('8')
    fireEvent.change(selector, { target: { value: '' } })
    expect(selector).toHaveValue('')
    expect(screen.queryByLabelText('نتیجه پیش‌نمایش دفتر ۱۴۰۴')).not.toBeInTheDocument()
  })

  it('renders persisted ledger source version history', async () => {
    vi.mocked(api.listLedgerSourceVersions).mockResolvedValue([receipt])
    render(<LedgerSourceUpload yearId={1404} onImported={vi.fn()} />)
    const history = await screen.findByLabelText('نسخه‌های دفتر ثبت‌شده')
    expect(history).toHaveTextContent('نسخه ۱')
    expect(history).toHaveTextContent('فرمول‌های حفظ‌شده: ۱')
    vi.mocked(api.listLedgerSourceRows).mockResolvedValueOnce({
      version_id: 9, mapping_version_id: 7, source_document_id: 10,
      filename: 'source_1404.xlsx', file_sha256: 'b'.repeat(64), total: 0, offset: 0, limit: 50, rows: [],
    })
    fireEvent.click(screen.getByRole('button', { name: 'مشاهده ردیف‌ها' }))
    expect(await screen.findByText('ردیفی با این فیلتر پیدا نشد.')).toBeInTheDocument()
    expect(api.listLedgerSourceRows).toHaveBeenCalledWith(1404, 9, '', '', 0)
  })

})
