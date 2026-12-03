import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from './client'

afterEach(() => {
  vi.restoreAllMocks()
})

describe('api client', () => {
  it('posts company creation as JSON and returns the parsed result', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ company_id: 1, year_id: 2, year: 1404, status: 'Draft' }),
    })
    vi.stubGlobal('fetch', fetchMock)

    const result = await api.createCompany('C1', 'شرکت نمونه', 1404)

    expect(result.year_id).toBe(2)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/companies')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body)).toEqual({ code: 'C1', name: 'شرکت نمونه', year: 1404 })
  })

  it('throws ApiError with the backend detail on failure', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: false, status: 422, json: async () => ({ detail: 'سال یافت نشد' }) }),
    )
    await expect(api.preflight(999)).rejects.toMatchObject({ status: 422, message: 'سال یافت نشد' })
    await expect(api.preflight(999)).rejects.toBeInstanceOf(ApiError)
  })

  it('builds the relative export URL', () => {
    expect(api.exportMappingsUrl(7)).toBe('/api/v1/years/7/mappings/export')
  })
})
