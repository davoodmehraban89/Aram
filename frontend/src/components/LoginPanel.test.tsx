import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import LoginPanel from './LoginPanel'

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return { ...actual, api: { login: vi.fn(), bootstrapAdmin: vi.fn() } }
})

import { api, ApiError } from '../api/client'

const identity = { username: 'root', display_name: 'مدیر', role: 'admin' }

describe('LoginPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('logs in with a trimmed username and clears the password on success', async () => {
    vi.mocked(api.login).mockResolvedValue(identity)
    render(<LoginPanel />)
    fireEvent.change(screen.getByLabelText('نام کاربری'), { target: { value: '  root  ' } })
    fireEvent.change(screen.getByLabelText('گذرواژه'), { target: { value: 'secret-pass' } })
    fireEvent.click(screen.getByRole('button', { name: 'ورود' }))

    await waitFor(() => expect(api.login).toHaveBeenCalledWith('root', 'secret-pass'))
    expect(api.bootstrapAdmin).not.toHaveBeenCalled()
    await waitFor(() => expect(screen.getByLabelText('گذرواژه')).toHaveValue(''))
  })

  it('switches to first-admin bootstrap and creates the admin before logging in', async () => {
    vi.mocked(api.bootstrapAdmin).mockResolvedValue({ username: 'root', role: 'admin' })
    vi.mocked(api.login).mockResolvedValue(identity)
    render(<LoginPanel />)

    fireEvent.click(screen.getByRole('button', { name: 'نخستین اجراست؟ مدیر اول را بسازید' }))
    expect(screen.getByRole('heading', { name: 'ساخت نخستین مدیر' })).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('نام کاربری'), { target: { value: 'root' } })
    fireEvent.change(screen.getByLabelText('گذرواژه'), { target: { value: 'long-enough-pass' } })
    fireEvent.click(screen.getByRole('button', { name: 'ساخت مدیر و ورود' }))

    await waitFor(() => expect(api.bootstrapAdmin).toHaveBeenCalledWith('root', 'long-enough-pass'))
    expect(api.login).toHaveBeenCalledWith('root', 'long-enough-pass')
  })

  it('shows an alert with the backend error on a failed login', async () => {
    vi.mocked(api.login).mockRejectedValue(new ApiError(401, 'نام کاربری یا گذرواژه نادرست است'))
    render(<LoginPanel />)
    fireEvent.change(screen.getByLabelText('نام کاربری'), { target: { value: 'root' } })
    fireEvent.change(screen.getByLabelText('گذرواژه'), { target: { value: 'wrong' } })
    fireEvent.click(screen.getByRole('button', { name: 'ورود' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('نام کاربری یا گذرواژه نادرست است')
  })

  it('returns to the login form from bootstrap mode', () => {
    render(<LoginPanel />)
    fireEvent.click(screen.getByRole('button', { name: 'نخستین اجراست؟ مدیر اول را بسازید' }))
    fireEvent.click(screen.getByRole('button', { name: 'بازگشت به ورود' }))
    expect(screen.getByRole('heading', { name: 'ورود به آرام' })).toBeInTheDocument()
  })
})
