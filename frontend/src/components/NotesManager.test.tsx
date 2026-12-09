import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import NotesManager from './NotesManager'

vi.mock('./DraftEditor', () => ({ default: ({yearId}: {yearId:number}) => <p>Draft panel {yearId}</p> }))

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return {
    ...actual,
    api: {
      listNotes: vi.fn(),
      listMappings: vi.fn(),
      updateNote: vi.fn(),
      deleteNote: vi.fn(),
      deleteMapping: vi.fn(),
    },
  }
})

import { api, ApiError } from '../api/client'

const note = { note_id: 9, note_number: '13', title: 'دارایی ثابت', statement: 'BS', section: 'Assets', role: null }
const mapping = { mapping_id: 1, account_code: '121669', target_note_id: 9, mapping_type: 'explicit' }

describe('NotesManager', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.listNotes).mockResolvedValue({ notes: [note] })
    vi.mocked(api.listMappings).mockResolvedValue({ mappings: [mapping] })
  })

  it('renders notes and their mappings', async () => {
    render(<NotesManager yearId={1} refreshKey={0} />)
    expect(await screen.findByDisplayValue('دارایی ثابت')).toBeInTheDocument()
    expect(screen.getByText('121669')).toBeInTheDocument()
    // The mapping row resolves the target note number from the notes list.
    expect(screen.getAllByText('13').length).toBeGreaterThan(0)
  })

  it('saves an edited title together with an explicit control role', async () => {
    vi.mocked(api.updateNote).mockResolvedValue({ note_id: 9, note_number: '13', title: 'عنوان جدید' })
    render(<NotesManager yearId={1} refreshKey={0} />)
    await screen.findByDisplayValue('دارایی ثابت')

    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'عنوان جدید' } })
    fireEvent.change(screen.getByRole('combobox', { name: 'نقش کنترلی یادداشت 13' }), { target: { value: 'cash' } })
    fireEvent.click(screen.getByRole('button', { name: 'ذخیره' }))

    await waitFor(() => expect(api.updateNote).toHaveBeenCalledWith(1, 9, { title: 'عنوان جدید', role: 'cash' }))
    expect(await screen.findByText('یادداشت به‌روز شد.')).toBeInTheDocument()
  })

  it('deletes a note', async () => {
    vi.mocked(api.deleteNote).mockResolvedValue({ deleted: 9 })
    render(<NotesManager yearId={1} refreshKey={0} />)
    await screen.findByDisplayValue('دارایی ثابت')
    fireEvent.click(screen.getAllByRole('button', { name: 'حذف' })[0])
    await waitFor(() => expect(api.deleteNote).toHaveBeenCalledWith(1, 9))
    expect(await screen.findByText('یادداشت حذف شد.')).toBeInTheDocument()
  })

  it('deletes a mapping', async () => {
    vi.mocked(api.deleteMapping).mockResolvedValue({ deleted: 1 })
    render(<NotesManager yearId={1} refreshKey={0} />)
    await screen.findByText('121669')
    fireEvent.click(screen.getAllByRole('button', { name: 'حذف' })[1])
    await waitFor(() => expect(api.deleteMapping).toHaveBeenCalledWith(1, 1))
    expect(await screen.findByText('نگاشت حذف شد.')).toBeInTheDocument()
  })

  it('shows empty-state messages when there are no notes or mappings', async () => {
    vi.mocked(api.listNotes).mockResolvedValue({ notes: [] })
    vi.mocked(api.listMappings).mockResolvedValue({ mappings: [] })
    render(<NotesManager yearId={1} refreshKey={0} />)
    expect(await screen.findByText('یادداشتی وجود ندارد.')).toBeInTheDocument()
    expect(screen.getByText('نگاشتی وجود ندارد.')).toBeInTheDocument()
  })

  it('surfaces a load error', async () => {
    vi.mocked(api.listNotes).mockRejectedValue(new ApiError(403, 'دسترسی ندارید'))
    render(<NotesManager yearId={1} refreshKey={0} />)
    expect(await screen.findByText('دسترسی ندارید')).toBeInTheDocument()
  })

  it('saves a title without a role when none is selected (role omitted)', async () => {
    vi.mocked(api.updateNote).mockResolvedValue({ note_id: 9, note_number: '13', title: 'دارایی ثابت' })
    render(<NotesManager yearId={1} refreshKey={0} />)
    await screen.findByDisplayValue('دارایی ثابت')
    fireEvent.click(screen.getByRole('button', { name: 'ذخیره' }))
    await waitFor(() => expect(api.updateNote).toHaveBeenCalledWith(1, 9, { title: 'دارایی ثابت' }))
  })

  it('surfaces an error when a save action fails', async () => {
    vi.mocked(api.updateNote).mockRejectedValue(new ApiError(422, 'عنوان نامعتبر'))
    render(<NotesManager yearId={1} refreshKey={0} />)
    await screen.findByDisplayValue('دارایی ثابت')
    fireEvent.click(screen.getByRole('button', { name: 'ذخیره' }))
    expect(await screen.findByText('عنوان نامعتبر')).toBeInTheDocument()
  })
})

it('opens the draft editor from normal NotesManager and changes period safely', async () => {
  const view=render(<NotesManager yearId={1} refreshKey={0}/>)
  fireEvent.click(screen.getByText('ویرایشگر پیش‌نویس یادداشت و زیریادداشت'))
  expect(await screen.findByText('Draft panel 1')).toBeInTheDocument()
  view.rerender(<NotesManager yearId={2} refreshKey={0}/>)
  expect(await screen.findByText('Draft panel 2')).toBeInTheDocument()
  fireEvent.click(screen.getByText('ویرایشگر پیش‌نویس یادداشت و زیریادداشت'))
  expect(screen.queryByText('Draft panel 2')).not.toBeInTheDocument()
})
