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

  it('attaches the session token to every request (R1)', async () => {
    sessionStorage.setItem('aram.token', 'tok-123')
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ chain_valid: true }),
    })
    vi.stubGlobal('fetch', fetchMock)
    // Re-import so the module picks up the stored token.
    const { api: freshApi } = await import('./client')
    await freshApi.auditVerify()
    const [, init] = fetchMock.mock.calls[0]
    expect(init.headers.Authorization).toBe('Bearer tok-123')
    sessionStorage.clear()
  })

  it('never sends an actor field on approve (R1)', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ approved: true }),
    })
    vi.stubGlobal('fetch', fetchMock)
    await api.approve(7)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/years/7/approve')
    expect(init.method).toBe('POST')
    expect(init.body).toBeUndefined()
  })

  it('downloads exports with the Authorization header, not a bare link (R1)', async () => {
    sessionStorage.setItem('aram.token', 'tok-xyz')
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      blob: async () => new Blob(['x']),
    })
    vi.stubGlobal('fetch', fetchMock)
    vi.stubGlobal('URL', { createObjectURL: vi.fn(() => 'blob:1'), revokeObjectURL: vi.fn() })
    const { api: freshApi } = await import('./client')
    await freshApi.downloadMappings(7)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/years/7/mappings/export')
    expect(init.headers.Authorization).toBe('Bearer tok-xyz')
    sessionStorage.clear()
  })

  it('clears the session when the server answers 401 (R1)', async () => {
    sessionStorage.setItem('aram.token', 'expired')
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: false, status: 401, json: async () => ({ detail: 'ورود لازم است.' }) }),
    )
    const { api: freshApi } = await import('./client')
    const { getToken } = await import('./session')
    await expect(freshApi.auditVerify()).rejects.toMatchObject({ status: 401 })
    expect(getToken()).toBeNull()
    expect(sessionStorage.getItem('aram.token')).toBeNull()
  })
})


it('previews without persistence and explicitly opts upload into strict validation', async () => {
  const fetchMock = vi.fn().mockResolvedValue({ok: true, json: async () => ({can_import: true})})
  vi.stubGlobal('fetch', fetchMock)
  const file = new File(['x'], 'sample.xlsx')
  await api.previewLedger(8, file)
  expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/years/8/ledger-preview')
  await api.uploadLedgerStrict(8, file)
  const [url, init] = fetchMock.mock.calls[1]
  expect(url).toBe('/api/v1/years/8/ledger')
  expect(init.body.get('strict')).toBe('true')
  expect(init.body.get('file')).toBe(file)
})

it('downloads year-specific blank and synthetic workbooks', async () => {
  const fetchMock = vi.fn().mockResolvedValue({ok: true, blob: async () => new Blob(['x'])})
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('URL', {createObjectURL: vi.fn(() => 'blob:sample'), revokeObjectURL: vi.fn()})
  await api.downloadLedger(8, false)
  await api.downloadLedger(8, true)
  expect(fetchMock.mock.calls.map(call => call[0])).toEqual(['/api/v1/years/8/ledger-template?sample=false', '/api/v1/years/8/ledger-template?sample=true'])
})

it('uses authenticated mapping onboarding endpoints', async () => {
  const fetchMock = vi.fn().mockResolvedValue({ok: true, json: async () => ({}), blob: async () => new Blob(['x'])})
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('URL', {createObjectURL: vi.fn(() => 'blob:mapping'), revokeObjectURL: vi.fn()})
  const file = new File(['x'], 'mappings.xlsx')
  await api.downloadMappingTemplate(3, false)
  await api.downloadMappingTemplate(3, true)
  await api.previewMappings(3, file)
  await api.importMappingsStrict(3, file)
  expect(fetchMock.mock.calls.map(call => call[0])).toEqual([
    '/api/v1/years/3/mapping-template?sample=false', '/api/v1/years/3/mapping-template?sample=true',
    '/api/v1/years/3/mappings/preview', '/api/v1/years/3/mappings/import-strict',
  ])
})

it('fetches and exports the authenticated reference catalog', async () => {
  const fetchMock=vi.fn().mockResolvedValue({ok:true,json:async()=>({nodes:[]}),blob:async()=>new Blob(['x'])})
  vi.stubGlobal('fetch',fetchMock)
  vi.stubGlobal('URL',{createObjectURL:vi.fn(()=>'blob:reference'),revokeObjectURL:vi.fn()})
  await api.referenceCatalog()
  await api.downloadReferenceCatalog()
  expect(fetchMock.mock.calls.map(call=>call[0])).toEqual(['/api/v1/reference-catalog','/api/v1/reference-catalog/export'])
})

it('sends the original mapping workbook and exact preview receipt using authenticated multipart', async () => {
  sessionStorage.setItem('aram.token', 'mapping-test-token')
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) })
  vi.stubGlobal('fetch', fetchMock)
  const file = new File(['original bytes'], 'mapping_1404.xlsx')
  const digest = 'a'.repeat(64)
  await api.previewMappingSource(3, file)
  await api.confirmMappingSource(3, file, 'preview-test', digest, 'request-test')
  await api.listMappingSourceVersions(3)
  expect(fetchMock.mock.calls.map(call => call[0])).toEqual([
    '/api/v1/years/3/mapping-source/preview',
    '/api/v1/years/3/mapping-source/confirm',
    '/api/v1/years/3/mapping-source/versions',
  ])
  const previewInit = fetchMock.mock.calls[0][1]
  const confirmInit = fetchMock.mock.calls[1][1]
  expect(previewInit.method).toBe('POST')
  expect(previewInit.body.get('file')).toBe(file)
  expect(confirmInit.method).toBe('POST')
  expect(confirmInit.body.get('file')).toBe(file)
  expect(confirmInit.body.get('preview_id')).toBe('preview-test')
  expect(confirmInit.body.get('file_sha256')).toBe(digest)
  expect(confirmInit.body.get('request_key')).toBe('request-test')
  for (const [, init] of fetchMock.mock.calls) {
    expect(init.headers.Authorization).toBe('Bearer mapping-test-token')
    expect(init.headers['Content-Type']).toBeUndefined()
  }
  sessionStorage.clear()
})

it('sends the original ledger workbook and bound mapping version through authenticated multipart', async () => {
  sessionStorage.setItem('aram.token', 'ledger-test-token')
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) })
  vi.stubGlobal('fetch', fetchMock)
  const file = new File(['original ledger bytes'], 'source_1404.xlsx')
  const digest = 'b'.repeat(64)
  await api.previewLedgerSource(1404, 7, file)
  await api.confirmLedgerSource(1404, file, 'ledger-preview', digest, 7, 'ledger-request', true)
  await api.listLedgerSourceVersions(1404)
  expect(fetchMock.mock.calls.map(call => call[0])).toEqual([
    '/api/v1/years/1404/ledger-source/preview',
    '/api/v1/years/1404/ledger-source/confirm',
    '/api/v1/years/1404/ledger-source/versions',
  ])
  const previewInit = fetchMock.mock.calls[0][1]
  const confirmInit = fetchMock.mock.calls[1][1]
  expect(previewInit.body.get('file')).toBe(file)
  expect(previewInit.body.get('mapping_version_id')).toBe('7')
  expect(confirmInit.body.get('file')).toBe(file)
  expect(confirmInit.body.get('preview_id')).toBe('ledger-preview')
  expect(confirmInit.body.get('file_sha256')).toBe(digest)
  expect(confirmInit.body.get('mapping_version_id')).toBe('7')
  expect(confirmInit.body.get('request_key')).toBe('ledger-request')
  expect(confirmInit.body.get('acknowledge_warnings')).toBe('true')
  for (const [, init] of fetchMock.mock.calls) {
    expect(init.headers.Authorization).toBe('Bearer ledger-test-token')
    expect(init.headers['Content-Type']).toBeUndefined()
  }
  sessionStorage.clear()
})


it('includes optional analysis query parameters only when supplied', async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) })
  vi.stubGlobal('fetch', fetchMock)

  await api.analysis(7)
  await api.analysis(7, 'A,B', true)

  expect(fetchMock.mock.calls.map((call) => call[0])).toEqual([
    '/api/v1/years/7/analysis',
    '/api/v1/years/7/analysis?keys=A%2CB&demo=true',
  ])
})
