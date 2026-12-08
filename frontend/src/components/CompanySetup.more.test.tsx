import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import CompanySetup from './CompanySetup'

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return { ...actual, api: { listPeriods: vi.fn().mockResolvedValue({ periods: [] }), createCompany: vi.fn() } }
})

import { api, ApiError } from '../api/client'

describe('CompanySetup — error handling', () => {
  it('trims the code and name and shows the backend error without calling onCreated', async () => {
    vi.mocked(api.createCompany).mockRejectedValue(new ApiError(422, 'کد تکراری است'))
    const onCreated = vi.fn()
    render(<CompanySetup onCreated={onCreated} />)
    fireEvent.change(screen.getByLabelText('کد شرکت'), { target: { value: '  C1  ' } })
    fireEvent.change(screen.getByLabelText('نام شرکت'), { target: { value: '  شرکت نمونه  ' } })
    fireEvent.click(screen.getByRole('button', { name: 'ایجاد' }))
    expect(await screen.findByText('کد تکراری است')).toBeInTheDocument()
    expect(api.createCompany).toHaveBeenCalledWith('C1', 'شرکت نمونه', 1404)
    expect(onCreated).not.toHaveBeenCalled()
    await waitFor(() => expect(screen.getByRole('button', { name: 'ایجاد' })).not.toBeDisabled())
  })

  it('stringifies a non-ApiError failure', async () => {
    vi.mocked(api.createCompany).mockRejectedValue(new Error('offline'))
    const onCreated = vi.fn()
    render(<CompanySetup onCreated={onCreated} />)
    fireEvent.change(screen.getByLabelText('کد شرکت'), { target: { value: 'C1' } })
    fireEvent.change(screen.getByLabelText('نام شرکت'), { target: { value: 'شرکت' } })
    fireEvent.click(screen.getByRole('button', { name: 'ایجاد' }))
    expect(await screen.findByText('Error: offline')).toBeInTheDocument()
  })
})
