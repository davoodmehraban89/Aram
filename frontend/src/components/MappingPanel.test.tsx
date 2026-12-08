import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import MappingPanel from './MappingPanel'

vi.mock('./ReferenceCatalog', () => ({default: () => null}))

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return {
    ...actual,
    api: {
      unknownAccounts: vi.fn(),
      listNotes: vi.fn().mockResolvedValue({notes: []}),
      createNote: vi.fn(),
      createMapping: vi.fn(),
      importMappingsStrict: vi.fn(),
      previewMappings: vi.fn().mockResolvedValue({can_import: true, count: 1, rows: [], errors: []}),
      downloadMappingTemplate: vi.fn(),
      downloadMappings: vi.fn(),
    },
  }
})

import { api, ApiError } from '../api/client'

const account = { account_full_code: '121669', account_name: 'حساب نمونه', closing: '1000', row_count: 3 }

describe('MappingPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.listNotes).mockResolvedValue({notes: []})
    vi.mocked(api.unknownAccounts).mockResolvedValue({ count: 1, accounts: [account] })
  })

  it('loads and renders the unmapped-account queue', async () => {
    render(<MappingPanel yearId={1} />)
    expect(await screen.findByText('121669')).toBeInTheDocument()
    expect(screen.getByText('حساب نمونه')).toBeInTheDocument()
  })

  it('shows the empty-queue message when nothing is unmapped', async () => {
    vi.mocked(api.unknownAccounts).mockResolvedValue({ count: 0, accounts: [] })
    render(<MappingPanel yearId={1} />)
    expect(await screen.findByText('حساب نگاشت‌نشده‌ای وجود ندارد.')).toBeInTheDocument()
  })

  it('maps an account to a new note once number and title are filled', async () => {
    vi.mocked(api.createNote).mockResolvedValue({ note_id: 9, note_number: '13' })
    vi.mocked(api.createMapping).mockResolvedValue({ mapping_id: 1, account_code: '121669' })
    render(<MappingPanel yearId={1} />)
    await screen.findByText('121669')

    const mapBtn = screen.getByRole('button', { name: 'نگاشت به یادداشت بالا' })
    expect(mapBtn).toBeDisabled()
    fireEvent.change(screen.getByLabelText('شمارهٔ یادداشت'), { target: { value: '13' } })
    fireEvent.change(screen.getByLabelText('عنوان یادداشت'), { target: { value: 'دارایی ثابت' } })
    expect(mapBtn).not.toBeDisabled()
    fireEvent.click(mapBtn)

    await waitFor(() => expect(api.createNote).toHaveBeenCalledWith(1, '13', 'دارایی ثابت', 'BS', 'Assets'))
    expect(api.createMapping).toHaveBeenCalledWith(1, '121669', 9)
    expect(await screen.findByText('حساب 121669 به یادداشت 13 نگاشت شد.')).toBeInTheDocument()
  })

  it('imports mappings from a file and reports created counts', async () => {
    vi.mocked(api.importMappingsStrict).mockResolvedValue({ created: 4, notes_created: 2, errors: [] })
    const { container } = render(<MappingPanel yearId={1} />)
    await screen.findByText('121669')
    const input = container.querySelector('input[type="file"]') as HTMLInputElement
    fireEvent.change(input, { target: { files: [new File(['x'], 'mapping.xlsx')] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش نگاشت' }))
    await screen.findByText(/آمادهٔ ثبت نگاشت/)
    fireEvent.click(screen.getByRole('button', { name: 'درون‌ریزی نگاشت‌ها' }))
    expect(await screen.findByText(/نگاشت و/)).toBeInTheDocument()
    expect(api.importMappingsStrict).toHaveBeenCalled()
  })

  it('surfaces import errors returned by the backend', async () => {
    vi.mocked(api.importMappingsStrict).mockResolvedValue({ created: 0, notes_created: 0, errors: ['ردیف ۲ نامعتبر', 'ردیف ۳ نامعتبر'] })
    const { container } = render(<MappingPanel yearId={1} />)
    await screen.findByText('121669')
    fireEvent.change(container.querySelector('input[type="file"]') as HTMLInputElement, { target: { files: [new File(['x'], 'm.xlsx')] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش نگاشت' }))
    await screen.findByText(/آمادهٔ ثبت نگاشت/)
    fireEvent.click(screen.getByRole('button', { name: 'درون‌ریزی نگاشت‌ها' }))
    expect(await screen.findByText('ردیف ۲ نامعتبر؛ ردیف ۳ نامعتبر')).toBeInTheDocument()
  })

  it('exports mappings through the authenticated download', async () => {
    render(<MappingPanel yearId={1} />)
    await screen.findByText('121669')
    fireEvent.click(screen.getByRole('button', { name: 'برون‌بری نگاشت‌ها' }))
    expect(api.downloadMappings).toHaveBeenCalledWith(1)
  })

  it('shows an error when the queue fails to load', async () => {
    vi.mocked(api.unknownAccounts).mockRejectedValue(new ApiError(403, 'دسترسی ندارید'))
    render(<MappingPanel yearId={1} />)
    expect(await screen.findByText('دسترسی ندارید')).toBeInTheDocument()
  })

  it('surfaces an error when creating the note for a mapping fails', async () => {
    vi.mocked(api.createNote).mockRejectedValue(new ApiError(422, 'شماره یادداشت تکراری'))
    render(<MappingPanel yearId={1} />)
    await screen.findByText('121669')
    fireEvent.change(screen.getByLabelText('شمارهٔ یادداشت'), { target: { value: '13' } })
    fireEvent.change(screen.getByLabelText('عنوان یادداشت'), { target: { value: 'دارایی' } })
    fireEvent.click(screen.getByRole('button', { name: 'نگاشت به یادداشت بالا' }))
    expect(await screen.findByText('شماره یادداشت تکراری')).toBeInTheDocument()
    expect(api.createMapping).not.toHaveBeenCalled()
  })

  it('surfaces an error when the mapping import request fails', async () => {
    vi.mocked(api.importMappingsStrict).mockRejectedValue(new ApiError(422, 'فایل نامعتبر'))
    const { container } = render(<MappingPanel yearId={1} />)
    await screen.findByText('121669')
    fireEvent.change(container.querySelector('input[type="file"]') as HTMLInputElement, { target: { files: [new File(['x'], 'm.xlsx')] } })
    fireEvent.click(screen.getByRole('button', { name: 'پیش‌نمایش نگاشت' }))
    await screen.findByText(/آمادهٔ ثبت نگاشت/)
    fireEvent.click(screen.getByRole('button', { name: 'درون‌ریزی نگاشت‌ها' }))
    expect(await screen.findByText('فایل نامعتبر')).toBeInTheDocument()
  })
})

it('reloads the mapping queue when a ledger import increments refreshKey', async () => {
  vi.mocked(api.unknownAccounts).mockResolvedValueOnce({count: 0, accounts: []})
    .mockResolvedValueOnce({count: 1, accounts: [account]})
  const {rerender} = render(<MappingPanel yearId={1} refreshKey={0} />)
  await screen.findByText('حساب نگاشت‌نشده‌ای وجود ندارد.')
  rerender(<MappingPanel yearId={1} refreshKey={1} />)
  expect(await screen.findByText('121669')).toBeInTheDocument()
  expect(api.unknownAccounts).toHaveBeenLastCalledWith(1)
})

it('downloads blank and synthetic templates and exposes download failure with retry', async () => {
  vi.mocked(api.downloadMappingTemplate).mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error('sample download failed')).mockResolvedValueOnce(undefined)
  render(<MappingPanel yearId={9} />)
  await screen.findByText('121669')
  fireEvent.click(screen.getByText('دانلود قالب خالی نگاشت'))
  await waitFor(() => expect(api.downloadMappingTemplate).toHaveBeenCalledWith(9, false))
  await waitFor(() => expect(screen.getByText('دانلود نمونهٔ مصنوعی نگاشت')).not.toBeDisabled())
  fireEvent.click(screen.getByText('دانلود نمونهٔ مصنوعی نگاشت'))
  expect(await screen.findByText('sample download failed')).toBeInTheDocument()
  fireEvent.click(screen.getByText('دانلود نمونهٔ مصنوعی نگاشت'))
  await waitFor(() => expect(screen.queryByText('sample download failed')).not.toBeInTheDocument())
})

it('shows precise preview diagnostics, blocks import and clears on year change', async () => {
  vi.mocked(api.previewMappings).mockResolvedValueOnce({can_import: false, count: 1, errors: [{sheet:'Mappings', row:3, column:'statement', reason:'invalid statement'}], rows:[{row:2, account_code:'001', account_name:'Synthetic', target_note_number:'8', note_title:'Sample', statement:'BS', section:'Assets', action:'add'}]})
  const {rerender} = render(<MappingPanel yearId={1} />)
  await screen.findByText('121669')
  fireEvent.change(screen.getByLabelText('فایل نگاشت'), {target: {files: [new File(['x'], 'bad.xlsx')]}})
  fireEvent.click(screen.getByText('پیش‌نمایش نگاشت'))
  expect(await screen.findByRole('alert')).toHaveTextContent('Mappings')
  expect(screen.getByRole('alert')).toHaveTextContent('statement')
  expect(screen.getByText('001')).toBeInTheDocument()
  expect(screen.getByText('درون‌ریزی نگاشت‌ها')).toBeDisabled()
  rerender(<MappingPanel yearId={2} />)
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('handles preview and current export errors and does nothing without a file', async () => {
  vi.mocked(api.previewMappings).mockRejectedValueOnce(new Error('preview failed'))
  vi.mocked(api.downloadMappings).mockRejectedValueOnce(new Error('export failed'))
  render(<MappingPanel yearId={1} />)
  await screen.findByText('121669')
  fireEvent.click(screen.getByText('پیش‌نمایش نگاشت'))
  expect(api.previewMappings).not.toHaveBeenCalled()
  fireEvent.change(screen.getByLabelText('فایل نگاشت'), {target: {files: [new File(['x'], 'bad.xlsx')]}})
  fireEvent.click(screen.getByText('پیش‌نمایش نگاشت'))
  expect(await screen.findByText('preview failed')).toBeInTheDocument()
  fireEvent.click(screen.getByText('برون‌بری نگاشت‌ها'))
  expect(await screen.findByText('export failed')).toBeInTheDocument()
})

it('reuses one existing destination ID for multiple accounts without creating notes', async () => {
  vi.mocked(api.listNotes).mockResolvedValue({notes:[{note_id:42,note_number:'5',title:'Existing topic',role:null,statement:'IS',section:'Revenue'}]})
  vi.mocked(api.unknownAccounts).mockResolvedValue({count:2,accounts:[account,{...account,account_full_code:'121670'}]})
  vi.mocked(api.createMapping).mockResolvedValue({mapping_id:1,account_code:account.account_full_code})
  render(<MappingPanel yearId={1} />)
  await screen.findByRole('option', {name:'5 — Existing topic (IS/Revenue)'})
  await waitFor(() => expect(screen.getAllByText('نگاشت به یادداشت بالا')[0]).not.toBeDisabled())
  fireEvent.click(screen.getAllByText('نگاشت به یادداشت بالا')[0])
  await screen.findByText('حساب 121669 به یادداشت 5 نگاشت شد.')
  await waitFor(() => expect(screen.getAllByText('نگاشت به یادداشت بالا')[1]).not.toBeDisabled())
  fireEvent.click(screen.getAllByText('نگاشت به یادداشت بالا')[1])
  await screen.findByText('حساب 121670 به یادداشت 5 نگاشت شد.')
  expect(api.createNote).not.toHaveBeenCalled()
  expect(api.createMapping).toHaveBeenCalledWith(1,'121669',42)
  expect(api.createMapping).toHaveBeenCalledWith(1,'121670',42)
})
