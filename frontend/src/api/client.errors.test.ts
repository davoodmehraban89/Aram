import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from './client'
import { getToken } from './session'

afterEach(() => {
  sessionStorage.clear()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

function mockFail(status: number, jsonImpl: () => Promise<unknown>) {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status, json: jsonImpl }))
}

describe('api client — error detail parsing', () => {
  it('stringifies a non-string error detail', async () => {
    mockFail(422, async () => ({ detail: [{ loc: ['body'], msg: 'invalid' }] }))
    await expect(api.me()).rejects.toMatchObject({
      status: 422,
      message: JSON.stringify([{ loc: ['body'], msg: 'invalid' }]),
    })
  })

  it('falls back to the HTTP status when the body has no detail', async () => {
    mockFail(500, async () => ({}))
    await expect(api.me()).rejects.toMatchObject({ status: 500, message: 'HTTP 500' })
  })

  it('keeps the default detail when the error body is not JSON', async () => {
    mockFail(503, async () => {
      throw new Error('not json')
    })
    await expect(api.me()).rejects.toBeInstanceOf(ApiError)
    await expect(api.me()).rejects.toMatchObject({ status: 503, message: 'HTTP 503' })
  })
})

describe('api client — download error paths', () => {
  it('clears the session and throws when a download answers 401', async () => {
    sessionStorage.setItem('aram.token', 'expired')
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 401 }))
    await expect(api.downloadMappings(3)).rejects.toMatchObject({ status: 401 })
    expect(getToken()).toBeNull()
  })

  it('throws an ApiError when a download fails with a non-401 status', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 500 }))
    await expect(api.downloadStatements(3, 'xlsx')).rejects.toMatchObject({ status: 500, message: 'HTTP 500' })
  })
})
