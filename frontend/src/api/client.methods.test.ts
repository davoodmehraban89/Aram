import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from './client'
import { getToken } from './session'

afterEach(() => {
  sessionStorage.clear()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

function mockOk(body: unknown = {}) {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => body })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

describe('api client — request shapes', () => {
  it('uploadLedger posts the file as multipart', async () => {
    const f = mockOk({ rows_for_year: 1 })
    await api.uploadLedger(3, new File(['x'], 'l.xlsx'))
    const [url, init] = f.mock.calls[0]
    expect(url).toBe('/api/v1/years/3/ledger')
    expect(init.method).toBe('POST')
    expect(init.body).toBeInstanceOf(FormData)
  })

  it('createNote posts the note fields and omits an absent role', async () => {
    const f = mockOk({ note_id: 1, note_number: '13' })
    await api.createNote(3, '13', 'دارایی', 'BS', 'Assets')
    const [url, init] = f.mock.calls[0]
    expect(url).toBe('/api/v1/years/3/notes')
    expect(JSON.parse(init.body)).toEqual({ note_number: '13', title: 'دارایی', statement: 'BS', section: 'Assets' })
  })

  it('createNote includes an explicit control role when given', async () => {
    const f = mockOk({ note_id: 1, note_number: '10' })
    await api.createNote(3, '10', 'نقد', 'BS', 'Assets', 'cash')
    expect(JSON.parse(f.mock.calls[0][1].body).role).toBe('cash')
  })

  it('createMapping posts account and target note', async () => {
    const f = mockOk({ mapping_id: 1, account_code: '121669' })
    await api.createMapping(3, '121669', 9)
    const [url, init] = f.mock.calls[0]
    expect(url).toBe('/api/v1/years/3/mappings')
    expect(JSON.parse(init.body)).toEqual({ account_code: '121669', target_note_id: 9 })
  })

  it('buildStatements POSTs to the build endpoint', async () => {
    const f = mockOk({ statements: [], unmapped_accounts: [] })
    await api.buildStatements(3)
    expect(f.mock.calls[0][0]).toBe('/api/v1/years/3/statements/build')
    expect(f.mock.calls[0][1].method).toBe('POST')
  })

  it('listStatements GETs the statements', async () => {
    const f = mockOk({ statements: [], section_labels_fa: {} })
    await api.listStatements(3)
    expect(f.mock.calls[0][0]).toBe('/api/v1/years/3/statements')
  })

  it('drillDown GETs a line drill-down', async () => {
    const f = mockOk({ line_id: 11, accounts: [] })
    await api.drillDown(11)
    expect(f.mock.calls[0][0]).toBe('/api/v1/statement-lines/11/drilldown')
  })

  it('unknownAccounts GETs the unmapped queue', async () => {
    const f = mockOk({ count: 0, accounts: [] })
    await api.unknownAccounts(3)
    expect(f.mock.calls[0][0]).toBe('/api/v1/years/3/unknown-accounts')
  })

  it('importMappings posts the file as multipart', async () => {
    const f = mockOk({ created: 1, notes_created: 1, errors: [] })
    await api.importMappings(3, new File(['x'], 'm.xlsx'))
    const [url, init] = f.mock.calls[0]
    expect(url).toBe('/api/v1/years/3/mappings/import')
    expect(init.body).toBeInstanceOf(FormData)
  })

  it('listNotes and listMappings GET their collections', async () => {
    const f = mockOk({ notes: [], mappings: [] })
    await api.listNotes(3)
    await api.listMappings(3)
    expect(f.mock.calls[0][0]).toBe('/api/v1/years/3/notes')
    expect(f.mock.calls[1][0]).toBe('/api/v1/years/3/mappings')
  })

  it('updateNote PUTs the patch as JSON', async () => {
    const f = mockOk({ note_id: 9, note_number: '13', title: 'جدید' })
    await api.updateNote(3, 9, { title: 'جدید', role: 'cash' })
    const [url, init] = f.mock.calls[0]
    expect(url).toBe('/api/v1/years/3/notes/9')
    expect(init.method).toBe('PUT')
    expect(JSON.parse(init.body)).toEqual({ title: 'جدید', role: 'cash' })
  })

  it('deleteNote and deleteMapping issue DELETE requests', async () => {
    const f = mockOk({ deleted: 1 })
    await api.deleteNote(3, 9)
    await api.deleteMapping(3, 1)
    expect(f.mock.calls[0][0]).toBe('/api/v1/years/3/notes/9')
    expect(f.mock.calls[0][1].method).toBe('DELETE')
    expect(f.mock.calls[1][0]).toBe('/api/v1/years/3/mappings/1')
    expect(f.mock.calls[1][1].method).toBe('DELETE')
  })

  it('me GETs the current identity', async () => {
    const f = mockOk({ username: 'root', display_name: 'مدیر', role: 'admin' })
    await api.me()
    expect(f.mock.calls[0][0]).toBe('/api/v1/auth/me')
  })

  it('bootstrapAdmin and createUser POST to /users', async () => {
    const f = mockOk({ username: 'root', role: 'admin' })
    await api.bootstrapAdmin('root', 'long-enough-pass')
    await api.createUser('ana', 'long-enough-pass', 'analyst')
    expect(f.mock.calls[0][0]).toBe('/api/v1/users')
    expect(JSON.parse(f.mock.calls[0][1].body)).toEqual({ username: 'root', password: 'long-enough-pass' }) // pragma: allowlist secret
    expect(JSON.parse(f.mock.calls[1][1].body)).toEqual({ username: 'ana', password: 'long-enough-pass', role: 'analyst' }) // pragma: allowlist secret
  })

  it('lockYear POSTs to the lock endpoint', async () => {
    const f = mockOk({ year_id: 3, status: 'Locked' })
    await api.lockYear(3)
    expect(f.mock.calls[0][0]).toBe('/api/v1/years/3/lock')
    expect(f.mock.calls[0][1].method).toBe('POST')
  })

  it('requestReopen POSTs the reason', async () => {
    const f = mockOk({ request_id: 5, status: 'Pending' })
    await api.requestReopen(3, 'اصلاح')
    expect(f.mock.calls[0][0]).toBe('/api/v1/years/3/reopen/request')
    expect(JSON.parse(f.mock.calls[0][1].body)).toEqual({ reason: 'اصلاح' })
  })

  it('approveReopen and reopenYear POST to their endpoints', async () => {
    const f = mockOk({ request_id: 5, status: 'Approved', year_id: 3 })
    await api.approveReopen(5)
    await api.reopenYear(3)
    expect(f.mock.calls[0][0]).toBe('/api/v1/reopen/5/approve')
    expect(f.mock.calls[1][0]).toBe('/api/v1/years/3/reopen')
  })

  it('backup POSTs the destination', async () => {
    const f = mockOk({ dest: '/tmp/b', manifest: { audit_chain_valid: true } })
    await api.backup('/tmp/b')
    expect(f.mock.calls[0][0]).toBe('/api/v1/backup')
    expect(JSON.parse(f.mock.calls[0][1].body)).toEqual({ dest: '/tmp/b' })
  })

  it('verifyBackup POSTs the destination', async () => {
    const f = mockOk({ valid: true, source_files: 1, audit_entries: 1 })
    await api.verifyBackup('/tmp/b')
    expect(f.mock.calls[0][0]).toBe('/api/v1/backup/verify')
  })
})

describe('api client — session lifecycle', () => {
  it('login stores the returned token and identity', async () => {
    mockOk({ token: 'tok-new', username: 'root', display_name: 'مدیر', role: 'admin' })
    const who = await api.login('root', 'pass')
    expect(who).toEqual({ username: 'root', display_name: 'مدیر', role: 'admin' })
    expect(getToken()).toBe('tok-new')
  })

  it('logout clears the session even if the request fails', async () => {
    sessionStorage.setItem('aram.token', 'tok-old')
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 500, json: async () => ({}) }))
    await expect(api.logout()).rejects.toBeTruthy()
    expect(getToken()).toBeNull()
  })

  it('downloadStatements builds the format query and authenticates the download', async () => {
    sessionStorage.setItem('aram.token', 'tok-dl')
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, blob: async () => new Blob(['x']) })
    vi.stubGlobal('fetch', fetchMock)
    vi.stubGlobal('URL', { createObjectURL: vi.fn(() => 'blob:1'), revokeObjectURL: vi.fn() })
    await api.downloadStatements(3, 'json')
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/years/3/statements/export?format=json')
    expect(init.headers.Authorization).toBe('Bearer tok-dl')
  })
})

it('draft endpoints use authenticated relative URLs and retain exact receipt command', async () => {
  const f=mockOk({})
  sessionStorage.setItem('aram.token','draft-session')
  const command={revision:1,digest:'a'.repeat(64),change:{operation:'insert' as const,note:'new',parent:null,position:7,number:'',title:'Synthetic',statement:'BS' as const,section:'Assets',renumber:true}}
  await api.draftRead(3); await api.draftRead(3,1); await api.draftCapture(3)
  await api.draftPreview(3,command); await api.draftApply(3,{...command,request_key:'same-key'})
  await api.draftEvaluate(3,1,'uuid/escaped')
  expect(f.mock.calls.map(c=>c[0])).toEqual(['/api/v1/years/3/draft','/api/v1/years/3/draft?revision=1','/api/v1/years/3/draft/capture','/api/v1/years/3/draft/preview','/api/v1/years/3/draft/apply','/api/v1/years/3/draft/evaluate/uuid%2Fescaped?revision=1'])
  expect(JSON.parse(f.mock.calls[4][1].body)).toEqual({...command,request_key:'same-key'})
  expect(f.mock.calls.every(c=>c[1].headers.Authorization==='Bearer draft-session')).toBe(true)
})

it.each(['xlsx', 'xlsx-print', 'json', 'docx', 'pdf'] as const)('statement %s download uses a real file extension', async (format) => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 200, blob: async () => new Blob(['synthetic']) }))
  vi.stubGlobal('URL', { createObjectURL: vi.fn(() => 'blob:synthetic'), revokeObjectURL: vi.fn() })
  let filename = ''
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) { filename = this.download })
  await api.downloadStatements(3, format)
  expect(filename).toBe(`statements-3.${format === 'xlsx-print' ? 'xlsx' : format}`)
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:synthetic')
})
