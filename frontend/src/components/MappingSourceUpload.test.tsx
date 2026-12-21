import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { MappingSourcePreview, MappingSourceVersionResult } from '../api/types'
import MappingSourceUpload from './MappingSourceUpload'

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return {
    ...actual,
    api: {
      previewMappingSource: vi.fn(),
      confirmMappingSource: vi.fn(),
      listMappingSourceVersions: vi.fn().mockResolvedValue([]),
    },
  }
})

import { api, ApiError } from '../api/client'

const preview: MappingSourcePreview = {
  preview_id: 'preview-1',
  filename: 'mapping_1404.xlsx',
  sheet_name: 'Data',
  file_sha256: 'a'.repeat(64),
  source_row_count: 497,
  source_column_count: 18,
  source_columns: [],
  formula_cell_count: 0,
  duplicate_key_group_count: 0,
  duplicate_key_groups: [],
  issues: [],
  can_confirm: true,
  sample_rows: [
    {
      source_row: 2,
      account_code: '8161',
      entry_type: 'OE',
      t1_code: '001',
      t4_code: '004',
      cap_class: '',
      note_number: '10',
      note_title: 'عنوان یادداشت',
      subnote_title: '',
    },
  ],
}

const receipt: MappingSourceVersionResult = {
  mapping_version_id: 7,
  version: 1,
  source_document_id: 9,
  file_sha256: 'a'.repeat(64),
  filename: 'mapping_1404.xlsx',
  row_count: 497,
  column_count: 18,
  replayed: false,
}

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}

function chooseFile() {
  const file = new File(['original'], 'mapping_1404.xlsx')
  fireEvent.change(screen.getByLabelText('فایل اصلی نگاشت ۱۴۰۴'), {
    target: { files: [file] },
  })
  fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش شیت Data' }))
  return file
}

async function startConfirmation() {
  chooseFile()
  await screen.findByLabelText('نتیجه پیش‌نمایش نگاشت')
  fireEvent.click(screen.getByRole('button', { name: 'تأیید و ثبت نسخه' }))
}

describe('MappingSourceUpload', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.listMappingSourceVersions).mockResolvedValue([])
    vi.mocked(api.previewMappingSource).mockResolvedValue(preview)
    vi.mocked(api.confirmMappingSource).mockResolvedValue(receipt)
  })

  it('previews and confirms the original file against its exact preview', async () => {
    const onConfirmed = vi.fn()
    const { container } = render(<MappingSourceUpload yearId={1404} onConfirmed={onConfirmed} />)
    const input = container.querySelector('input[type="file"]') as HTMLInputElement
    const file = new File(['original-xlsx-bytes'], 'mapping_1404.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    })
    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش شیت Data' }))

    expect(await screen.findByLabelText('نتیجه پیش‌نمایش نگاشت')).toBeInTheDocument()
    expect(api.previewMappingSource).toHaveBeenCalledWith(1404, file)

    fireEvent.click(screen.getByRole('button', { name: 'تأیید و ثبت نسخه' }))
    expect(await screen.findByText(/نسخهٔ ۱/)).toBeInTheDocument()
    expect(api.confirmMappingSource).toHaveBeenCalledWith(
      1404,
      file,
      'preview-1',
      'a'.repeat(64),
      expect.any(String),
    )
    await waitFor(() => expect(onConfirmed).toHaveBeenCalledWith(receipt))
  })

  it('clears the previous preview when the selected file changes', async () => {
    const { container } = render(<MappingSourceUpload yearId={1404} onConfirmed={vi.fn()} />)
    const input = container.querySelector('input[type="file"]') as HTMLInputElement
    const first = new File(['first'], 'mapping_1404.xlsx')
    fireEvent.change(input, { target: { files: [first] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش شیت Data' }))
    await screen.findByLabelText('نتیجه پیش‌نمایش نگاشت')

    const second = new File(['changed'], 'mapping_1404.xlsx')
    fireEvent.change(input, { target: { files: [second] } })
    await waitFor(() => {
      expect(screen.queryByLabelText('نتیجه پیش‌نمایش نگاشت')).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'تأیید و ثبت نسخه' })).toBeDisabled()
    })
    expect(api.confirmMappingSource).not.toHaveBeenCalled()
  })

  it('clears a preview when the selected fiscal year changes', async () => {
    const { container, rerender } = render(
      <MappingSourceUpload yearId={1404} onConfirmed={vi.fn()} />,
    )
    const input = container.querySelector('input[type="file"]') as HTMLInputElement
    fireEvent.change(input, { target: { files: [new File(['year-1404'], 'mapping_1404.xlsx')] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش شیت Data' }))
    await screen.findByLabelText('نتیجه پیش‌نمایش نگاشت')

    rerender(<MappingSourceUpload yearId={1403} onConfirmed={vi.fn()} />)
    await waitFor(() => {
      expect(screen.queryByLabelText('نتیجه پیش‌نمایش نگاشت')).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'تأیید و ثبت نسخه' })).toBeDisabled()
    })
    expect(api.listMappingSourceVersions).toHaveBeenLastCalledWith(1403)
  })

  it('shows exact Data-sheet row and column diagnostics and blocks confirmation', async () => {
    vi.mocked(api.previewMappingSource).mockResolvedValue({
      ...preview,
      can_confirm: false,
      issues: [{ sheet: 'Data', row: 17, column: 'A', reason: 'کد حساب خالی است.' }],
    })
    const { container } = render(<MappingSourceUpload yearId={1404} onConfirmed={vi.fn()} />)
    const input = container.querySelector('input[type="file"]') as HTMLInputElement
    fireEvent.change(input, { target: { files: [new File(['bad'], 'mapping_1404.xlsx')] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش شیت Data' }))

    expect(await screen.findByText(/ردیف ۱۷، ستون A/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'تأیید و ثبت نسخه' })).toBeDisabled()
    expect(api.confirmMappingSource).not.toHaveBeenCalled()
  })

  it('shows duplicate groups, blank dimensions, subnote fallback and retained replay history', async () => {
    const replay = { ...receipt, replayed: true }
    vi.mocked(api.listMappingSourceVersions).mockResolvedValue([replay])
    vi.mocked(api.confirmMappingSource).mockResolvedValue(replay)
    vi.mocked(api.previewMappingSource).mockResolvedValue({
      ...preview,
      duplicate_key_group_count: 1,
      sample_rows: [
        { ...preview.sample_rows[0], t1_code: '', t4_code: '', note_number: '',
          note_title: '', subnote_title: 'فقط شرح فرعی' },
        { ...preview.sample_rows[0], source_row: 3, note_title: '', subnote_title: '' },
      ],
    })
    const onConfirmed = vi.fn()
    render(<MappingSourceUpload yearId={1404} onConfirmed={onConfirmed} />)
    expect(await screen.findByLabelText('نسخه‌های نگاشت ثبت‌شده')).toBeInTheDocument()
    chooseFile()
    expect(await screen.findByText('فقط شرح فرعی')).toBeInTheDocument()
    expect(screen.getByText(/گروه کلید تکراری/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'تأیید و ثبت نسخه' }))
    expect(await screen.findByText(/رسید قبلی بازیابی شد/)).toBeInTheDocument()
    await waitFor(() => expect(onConfirmed).toHaveBeenCalledWith(replay))
  })

  it.each([new ApiError(422, 'خطای ساختار نگاشت'), 'خطای ساختار نگاشت'])(
    'reports a preview failure and allows a new attempt (%s)', async (failure) => {
      vi.mocked(api.previewMappingSource).mockRejectedValueOnce(failure)
      render(<MappingSourceUpload yearId={1404} onConfirmed={vi.fn()} />)
      chooseFile()
      expect(await screen.findByRole('alert')).toHaveTextContent('خطای ساختار نگاشت')
      expect(screen.getByRole('button', { name: 'تأیید و ثبت نسخه' })).toBeDisabled()
      fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش شیت Data' }))
      expect(await screen.findByLabelText('نتیجه پیش‌نمایش نگاشت')).toBeInTheDocument()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    },
  )

  it.each([new ApiError(409, 'تأیید ناموفق'), 'تأیید ناموفق'])(
    'keeps the original idempotency key when confirmation is retried (%s)', async (failure) => {
      vi.mocked(api.confirmMappingSource).mockRejectedValueOnce(failure)
      const onConfirmed = vi.fn()
      render(<MappingSourceUpload yearId={1404} onConfirmed={onConfirmed} />)
      await startConfirmation()
      expect(await screen.findByRole('alert')).toHaveTextContent('تأیید ناموفق')
      expect(onConfirmed).not.toHaveBeenCalled()
      fireEvent.click(screen.getByRole('button', { name: 'تأیید و ثبت نسخه' }))
      await waitFor(() => expect(onConfirmed).toHaveBeenCalledWith(receipt))
      expect(api.confirmMappingSource).toHaveBeenCalledTimes(2)
      expect(vi.mocked(api.confirmMappingSource).mock.calls[1]).toEqual(
        vi.mocked(api.confirmMappingSource).mock.calls[0],
      )
    },
  )

  it.each([new ApiError(500, 'خطای تاریخچه'), 'خطای تاریخچه'])(
    'reports a failed version-history request (%s)', async (failure) => {
      vi.mocked(api.listMappingSourceVersions).mockRejectedValueOnce(failure)
      render(<MappingSourceUpload yearId={1404} onConfirmed={vi.fn()} />)
      expect(await screen.findByRole('alert')).toHaveTextContent('خطای تاریخچه')
    },
  )

  it.each([false, true])('discards late preview completion after a year change (reject=%s)', async (reject) => {
    const pending = deferred<MappingSourcePreview>()
    vi.mocked(api.previewMappingSource).mockReturnValueOnce(pending.promise)
    const onConfirmed = vi.fn()
    const { rerender } = render(<MappingSourceUpload yearId={1404} onConfirmed={onConfirmed} />)
    chooseFile()
    rerender(<MappingSourceUpload yearId={1403} onConfirmed={onConfirmed} />)
    await act(async () => {
      if (reject) pending.reject(new Error('old preview'))
      else pending.resolve(preview)
    })
    expect(screen.queryByLabelText('نتیجه پیش‌نمایش نگاشت')).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'تأیید و ثبت نسخه' })).toBeDisabled()
  })

  it.each([false, true])('discards late confirmation completion after a year change (reject=%s)', async (reject) => {
    const pending = deferred<MappingSourceVersionResult>()
    vi.mocked(api.confirmMappingSource).mockReturnValueOnce(pending.promise)
    const onConfirmed = vi.fn()
    const { rerender } = render(<MappingSourceUpload yearId={1404} onConfirmed={onConfirmed} />)
    await startConfirmation()
    rerender(<MappingSourceUpload yearId={1403} onConfirmed={onConfirmed} />)
    await act(async () => {
      if (reject) pending.reject(new Error('old confirmation'))
      else pending.resolve(receipt)
    })
    expect(onConfirmed).not.toHaveBeenCalled()
    expect(screen.queryByText(/نسخهٔ ۱/)).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it.each([false, true])('discards late history completion after a year change (reject=%s)', async (reject) => {
    const pending = deferred<MappingSourceVersionResult[]>()
    vi.mocked(api.listMappingSourceVersions).mockReturnValueOnce(pending.promise)
    const { rerender } = render(<MappingSourceUpload yearId={1404} onConfirmed={vi.fn()} />)
    rerender(<MappingSourceUpload yearId={1403} onConfirmed={vi.fn()} />)
    await act(async () => {
      if (reject) pending.reject(new Error('old history'))
      else pending.resolve([receipt])
    })
    expect(screen.queryByLabelText('نسخه‌های نگاشت ثبت‌شده')).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('does not refresh the previous year after the confirmation history request completes late', async () => {
    const pending = deferred<MappingSourceVersionResult[]>()
    vi.mocked(api.listMappingSourceVersions)
      .mockResolvedValueOnce([]).mockReturnValueOnce(pending.promise)
    const onConfirmed = vi.fn()
    const { rerender } = render(<MappingSourceUpload yearId={1404} onConfirmed={onConfirmed} />)
    await startConfirmation()
    await waitFor(() => expect(api.listMappingSourceVersions).toHaveBeenCalledTimes(2))
    rerender(<MappingSourceUpload yearId={1403} onConfirmed={onConfirmed} />)
    await act(async () => pending.resolve([receipt]))
    expect(onConfirmed).not.toHaveBeenCalled()
    expect(screen.queryByLabelText('نسخه‌های نگاشت ثبت‌شده')).not.toBeInTheDocument()
  })

  it('disables preview after the file selection is cleared', () => {
    render(<MappingSourceUpload yearId={1404} onConfirmed={vi.fn()} />)
    fireEvent.change(screen.getByLabelText('فایل اصلی نگاشت ۱۴۰۴'), { target: { files: [] } })
    expect(screen.getByRole('button', { name: 'پیش‌نمایش شیت Data' })).toBeDisabled()
  })
})
