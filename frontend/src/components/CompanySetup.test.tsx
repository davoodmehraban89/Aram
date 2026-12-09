import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import CompanySetup from './CompanySetup'

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return { ...actual, api: { createCompany: vi.fn(), listPeriods: vi.fn().mockResolvedValue({ periods: [] }) } }
})

describe('CompanySetup', () => {
  it('creates a company and reports the result', async () => {
    vi.mocked(api.createCompany).mockResolvedValue({
      company_id: 1,
      year_id: 2,
      year: 1404,
      status: 'Draft',
    })
    const onCreated = vi.fn()
    render(<CompanySetup onCreated={onCreated} />)

    fireEvent.change(screen.getByLabelText('کد شرکت'), { target: { value: 'C1' } })
    fireEvent.change(screen.getByLabelText('نام شرکت'), { target: { value: 'شرکت نمونه' } })
    fireEvent.click(screen.getByRole('button', { name: 'ایجاد' }))

    await waitFor(() => expect(onCreated).toHaveBeenCalledWith(expect.objectContaining({ year_id: 2 })))
    expect(api.createCompany).toHaveBeenCalledWith('C1', 'شرکت نمونه', 1404)
  })
})

it('opens a saved period without creating a company', async () => {
  const period = { company_id: 1, company_name: 'Synthetic', year_id: 7, year: 1404, status: 'Draft' }
  vi.mocked(api.listPeriods).mockResolvedValue({ periods: [period] })
  const opened = vi.fn()
  render(<CompanySetup onCreated={opened} />)
  const select = await screen.findByLabelText('باز کردن دورهٔ ذخیره‌شده')
  fireEvent.change(select, { target: { value: '7' } })
  expect(opened).toHaveBeenCalledWith(period)
})

it('shows the newly created period immediately and retains it after a late initial list', async () => {
  let finishList!: (result: Awaited<ReturnType<typeof api.listPeriods>>) => void
  vi.mocked(api.listPeriods).mockReturnValueOnce(new Promise((resolve) => { finishList = resolve }))
  const created = { company_id: 4, year_id: 12, year: 1404, status: 'Draft' }
  vi.mocked(api.createCompany).mockResolvedValueOnce(created)
  const opened = vi.fn()
  render(<CompanySetup onCreated={opened} />)
  fireEvent.change(screen.getByLabelText('کد شرکت'), { target: { value: 'SYNTHETIC' } })
  fireEvent.change(screen.getByLabelText('نام شرکت'), { target: { value: 'Synthetic new company' } })
  fireEvent.click(screen.getByRole('button', { name: 'ایجاد' }))
  expect(await screen.findByRole('option', { name: 'Synthetic new company — 1404' })).toHaveValue('12')
  finishList({ periods: [] })
  await waitFor(() => expect(screen.getByRole('option', { name: 'Synthetic new company — 1404' })).toHaveValue('12'))
  fireEvent.change(screen.getByLabelText('باز کردن دورهٔ ذخیره‌شده'), { target: { value: '12' } })
  expect(opened).toHaveBeenLastCalledWith({ ...created, company_name: 'Synthetic new company' })
})

it('preserves saved periods and deduplicates a create response already visible in the list', async () => {
  const old = { company_id: 1, company_name: 'Synthetic old', year_id: 1, year: 1403, status: 'Draft' }
  const saved = { company_id: 4, company_name: 'Synthetic new', year_id: 12, year: 1404, status: 'Draft' }
  vi.mocked(api.listPeriods).mockResolvedValueOnce({ periods: [old, saved] })
  vi.mocked(api.createCompany).mockResolvedValueOnce(saved)
  const opened = vi.fn()
  render(<CompanySetup onCreated={opened} />)
  await screen.findByRole('option', { name: 'Synthetic old — 1403' })
  fireEvent.change(screen.getByLabelText('کد شرکت'), { target: { value: 'SYNTHETIC' } })
  fireEvent.change(screen.getByLabelText('نام شرکت'), { target: { value: 'Synthetic new' } })
  fireEvent.click(screen.getByRole('button', { name: 'ایجاد' }))
  await waitFor(() => expect(opened).toHaveBeenCalled())
  expect(screen.getAllByRole('option', { name: 'Synthetic new — 1404' })).toHaveLength(1)
  expect(screen.getByRole('option', { name: 'Synthetic old — 1403' })).toBeInTheDocument()
})
