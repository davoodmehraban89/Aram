import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearSession, getToken, setSession, subscribe } from '../api/session'
import StatementView from './StatementView'

// Keep the real API transport: the user click must reach fetch, including 401 handling.
const formats = [
  ['xlsx', 'خروجی اکسل'],
  ['json', 'خروجی JSON'],
  ['docx', 'خروجی Word'],
  ['xlsx-print', 'خروجی چاپی اکسل'],
  ['pdf', 'خروجی PDF'],
] as const

function response(status = 200): Response {
  return {
    ok: status === 200,
    status,
    json: async () => ({ statements: [], section_labels_fa: {} }),
    blob: async () => new Blob(['export']),
  } as Response
}

const fetchMock = vi.fn<typeof fetch>()
const revoke = vi.fn()

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockReset().mockResolvedValue(response())
  vi.stubGlobal('URL', { createObjectURL: vi.fn(() => 'blob:export'), revokeObjectURL: revoke })
  revoke.mockClear()
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  setSession('test-session', { username: 'test', display_name: 'آزمون', role: 'reviewer' })
})

afterEach(() => {
  clearSession()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

async function openView() {
  render(<StatementView yearId={7} refreshKey={0} />)
  await screen.findByText(/صورتی برای نمایش وجود ندارد/)
  // Finish the initial request before supplying the download response.
  expect(fetchMock).toHaveBeenCalledWith('/api/v1/years/7/statements', expect.anything())
}

describe('statement export through the real API client', () => {
  it.each(formats)('downloads %s with session headers and releases the object URL', async (format, label) => {
    await openView()
    fireEvent.click(screen.getByRole('button', { name: label }))
    await waitFor(() => expect(revoke).toHaveBeenCalledWith('blob:export'))
    expect(fetchMock).toHaveBeenLastCalledWith(
      `/api/v1/years/7/statements/export?format=${format}`,
      { headers: { Authorization: 'Bearer test-session' } },
    )
    expect(HTMLAnchorElement.prototype.click).toHaveBeenCalledOnce()
    expect(screen.getByRole('button', { name: label })).toBeEnabled()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows pending feedback and prevents overlapping exports/builds', async () => {
    await openView()
    let finish!: (value: Response) => void
    fetchMock.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
    fireEvent.click(screen.getByRole('button', { name: 'خروجی PDF' }))
    expect(screen.getByRole('status')).toHaveTextContent('در حال دریافت خروجی')
    for (const [, label] of formats) expect(screen.getByRole('button', { name: label })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'ساخت صورت‌های مالی' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'خروجی JSON' }))
    expect(fetchMock).toHaveBeenCalledTimes(2) // one list, one export
    await act(async () => { finish(response()) })
    await waitFor(() => expect(screen.queryByRole('status')).not.toBeInTheDocument())
    for (const [, label] of formats) expect(screen.getByRole('button', { name: label })).toBeEnabled()
  })

  it('shows a server failure and permits a successful retry without stale error', async () => {
    await openView()
    fetchMock.mockResolvedValueOnce(response(500))
    fireEvent.click(screen.getByRole('button', { name: 'خروجی اکسل' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('دریافت خروجی ناموفق بود: HTTP 500')
    expect(revoke).not.toHaveBeenCalled()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'خروجی اکسل' })).toBeEnabled()
    fireEvent.click(screen.getByRole('button', { name: 'خروجی اکسل' }))
    await waitFor(() => expect(revoke).toHaveBeenCalledOnce())
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(getToken()).toBe('test-session')
  })

  it('clears the expired session and notifies the existing auth subscribers on 401', async () => {
    await openView()
    const changed = vi.fn()
    const unsubscribe = subscribe(changed)
    try {
      fetchMock.mockResolvedValueOnce(response(401))
      fireEvent.click(screen.getByRole('button', { name: 'خروجی Word' }))
      expect(await screen.findByRole('alert')).toHaveTextContent('HTTP 401')
      expect(getToken()).toBeNull()
      expect(changed).toHaveBeenCalledOnce()
      expect(revoke).not.toHaveBeenCalled()
      expect(screen.getByRole('button', { name: 'خروجی Word' })).toBeEnabled()
    } finally {
      unsubscribe()
    }
  })

  it('catches a network rejection rather than leaving an unhandled Promise', async () => {
    await openView()
    fetchMock.mockRejectedValueOnce(new TypeError('Network unavailable'))
    fireEvent.click(screen.getByRole('button', { name: 'خروجی چاپی اکسل' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Network unavailable')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'خروجی چاپی اکسل' })).toBeEnabled()
  })
})
