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
