import { fireEvent, render, screen, waitFor } from '@testing-library/react'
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

import { api } from '../api/client'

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
})
