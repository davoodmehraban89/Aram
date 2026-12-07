import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { DrillDownResult, Statement } from '../api/types'
import StatementView from './StatementView'

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return {
    ...actual,
    api: {
      listStatements: vi.fn(),
      buildStatements: vi.fn(),
      drillDown: vi.fn(),
      downloadStatements: vi.fn(),
    },
  }
})

import { api, ApiError } from '../api/client'

const bs: Statement = {
  id: 1,
  type: 'BS',
  label_fa: 'ترازنامه',
  version: 1,
  lines: [{ id: 11, line_order: 1, label: 'دارایی‌های جاری', mapped_total: '1000', target_note_id: 9 }],
}
const is: Statement = {
  id: 2,
  type: 'IS',
  label_fa: 'سود و زیان',
  version: 1,
  lines: [{ id: 21, line_order: 1, label: 'درآمدها', mapped_total: '2000', target_note_id: null }],
}

const drill: DrillDownResult = {
  line_id: 11,
  line_label: 'دارایی‌های جاری',
  mapped_total: '1000',
  note: { id: 9, note_number: '13', title: 'دارایی ثابت' },
  accounts: [
    {
      account_full_code: '121669',
      account_name: 'حساب نمونه',
      closing: '1000',
      statement_balance: null,
      effective_balance: '1000',
      source: { filename: 'source_1404.xlsx', file_hash: 'abc', sheet: 'Source', row: 5 },
    },
  ],
}

describe('StatementView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.listStatements).mockResolvedValue({ statements: [bs, is], section_labels_fa: {} })
  })

  it('loads statements and shows the balance-sheet line by default', async () => {
    render(<StatementView yearId={1} refreshKey={0} />)
    expect(await screen.findByText('دارایی‌های جاری')).toBeInTheDocument()
  })

  it.each([
    ['9007199254740993', '۹٬۰۰۷٬۱۹۹٬۲۵۴٬۷۴۰٬۹۹۳'],
    ['-9007199254740993', '\u200e−۹٬۰۰۷٬۱۹۹٬۲۵۴٬۷۴۰٬۹۹۳'],
    ['0', '۰'],
    [null, '—'],
  ])('renders the exact API amount %s in the statement row', async (amount, expected) => {
    vi.mocked(api.listStatements).mockResolvedValue({
      statements: [{ ...bs, lines: [{ ...bs.lines[0], mapped_total: amount }] }],
      section_labels_fa: {},
    })
    render(<StatementView yearId={1} refreshKey={0} />)
    const row = (await screen.findByText('دارایی‌های جاری')).closest('tr')!
    expect(row.cells[2].textContent).toBe(expected)
  })

  it('switches to the income statement tab', async () => {
    render(<StatementView yearId={1} refreshKey={0} />)
    await screen.findByText('دارایی‌های جاری')
    fireEvent.click(screen.getByRole('button', { name: 'IS' }))
    expect(await screen.findByText('درآمدها')).toBeInTheDocument()
  })

  it('builds statements and surfaces unmapped accounts', async () => {
    vi.mocked(api.buildStatements).mockResolvedValue({ statements: [], unmapped_accounts: ['999999'] })
    render(<StatementView yearId={1} refreshKey={0} />)
    await screen.findByText('دارایی‌های جاری')
    fireEvent.click(screen.getByRole('button', { name: 'ساخت صورت‌های مالی' }))
    expect(await screen.findByText(/حساب‌های نگاشت‌نشده: 999999/)).toBeInTheDocument()
    expect(api.buildStatements).toHaveBeenCalledWith(1)
  })

  it('opens a drill-down for a line and closes it again', async () => {
    vi.mocked(api.drillDown).mockResolvedValue(drill)
    render(<StatementView yearId={1} refreshKey={0} />)
    await screen.findByText('دارایی‌های جاری')
    fireEvent.click(screen.getByRole('button', { name: 'مشاهدهٔ منبع' }))
    expect(await screen.findByText(/ریشه‌یابی: دارایی‌های جاری/)).toBeInTheDocument()
    expect(api.drillDown).toHaveBeenCalledWith(11)
    fireEvent.click(screen.getByRole('button', { name: 'بستن' }))
    await waitFor(() => expect(screen.queryByText(/ریشه‌یابی:/)).not.toBeInTheDocument())
  })

  it('exports statements as xlsx and json through the authenticated download', async () => {
    render(<StatementView yearId={1} refreshKey={0} />)
    await screen.findByText('دارایی‌های جاری')
    fireEvent.click(screen.getByRole('button', { name: 'خروجی اکسل' }))
    await waitFor(() => expect(api.downloadStatements).toHaveBeenCalledWith(1, 'xlsx'))
    await waitFor(() => expect(screen.getByRole('button', { name: 'خروجی اکسل' })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: 'خروجی JSON' }))
    await waitFor(() => expect(api.downloadStatements).toHaveBeenCalledWith(1, 'json'))
    await waitFor(() => expect(screen.getByRole('button', { name: 'خروجی اکسل' })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: 'خروجی Word' }))
    await waitFor(() => expect(api.downloadStatements).toHaveBeenCalledWith(1, 'docx'))
    await waitFor(() => expect(screen.getByRole('button', { name: 'خروجی اکسل' })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: 'خروجی چاپی اکسل' }))
    await waitFor(() => expect(api.downloadStatements).toHaveBeenCalledWith(1, 'xlsx-print'))
    await waitFor(() => expect(screen.getByRole('button', { name: 'خروجی اکسل' })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: 'خروجی PDF' }))
    await waitFor(() => expect(api.downloadStatements).toHaveBeenCalledWith(1, 'pdf'))
    await waitFor(() => expect(screen.getByRole('button', { name: 'خروجی اکسل' })).toBeEnabled())
  })

  it('shows the empty-state hint when no statement exists', async () => {
    vi.mocked(api.listStatements).mockResolvedValue({ statements: [], section_labels_fa: {} })
    render(<StatementView yearId={1} refreshKey={0} />)
    expect(await screen.findByText(/صورتی برای نمایش وجود ندارد/)).toBeInTheDocument()
  })

  it('surfaces a load error', async () => {
    vi.mocked(api.listStatements).mockRejectedValue(new ApiError(403, 'دسترسی ندارید'))
    render(<StatementView yearId={1} refreshKey={0} />)
    expect(await screen.findByText('دسترسی ندارید')).toBeInTheDocument()
  })

  it('surfaces an error when the build fails', async () => {
    vi.mocked(api.buildStatements).mockRejectedValue(new ApiError(409, 'سال قفل است'))
    render(<StatementView yearId={1} refreshKey={0} />)
    await screen.findByText('دارایی‌های جاری')
    fireEvent.click(screen.getByRole('button', { name: 'ساخت صورت‌های مالی' }))
    expect(await screen.findByText('سال قفل است')).toBeInTheDocument()
  })

  it('surfaces an error when a drill-down fails', async () => {
    vi.mocked(api.drillDown).mockRejectedValue(new ApiError(404, 'خط یافت نشد'))
    render(<StatementView yearId={1} refreshKey={0} />)
    await screen.findByText('دارایی‌های جاری')
    fireEvent.click(screen.getByRole('button', { name: 'مشاهدهٔ منبع' }))
    expect(await screen.findByText('خط یافت نشد')).toBeInTheDocument()
  })

  it('shows the empty-line hint for a statement with no lines', async () => {
    vi.mocked(api.listStatements).mockResolvedValue({
      statements: [{ id: 1, type: 'BS', label_fa: 'ترازنامه', version: 1, lines: [] }],
      section_labels_fa: {},
    })
    render(<StatementView yearId={1} refreshKey={0} />)
    expect(await screen.findByText('این صورت هنوز ساخته نشده است.')).toBeInTheDocument()
  })
})
