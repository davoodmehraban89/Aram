import type {
  DraftState, DraftCommand, DraftApply, DraftPreview, DraftEvaluation,
  LedgerPreview,
  LedgerSourcePreview,
  LedgerSourceRowsPage,
  LedgerSourceVersionResult,
  MappingSourceEntriesPage,
  LedgerBalanceTransferResult,
  LedgerBalanceTransfersPage,
  CreateLedgerBalanceTransfer,
  MappingPreview,
  MappingSourcePreview,
  MappingSourceVersionResult,
  ReferenceCatalogData,
  AnalysisResult,
  ApproveResult,
  BuildResult,
  CompanyResult,
  DrillDownResult,
  LedgerImportResult,
  MappingImportResult,
  MappingResult,
  NoteResult,
  NoteRole,
  NoteSummary,
  PreflightResult,
  StatementsResult,
  UnknownAccountsResult,
} from './types'
import { authHeaders, clearSession, setSession, type Identity } from './session'

const BASE = '/api/v1'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
    this.name = 'ApiError'
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { ...authHeaders(), ...(init?.headers as Record<string, string> | undefined) },
  })
  if (res.status === 401) {
    // The session is gone (expired, revoked, or never existed): drop it so the
    // UI returns to the login screen instead of retrying with a dead token.
    clearSession()
  }
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const body = (await res.json()) as { detail?: unknown }
      if (body.detail !== undefined) {
        detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
      }
    } catch {
      /* keep default detail */
    }
    throw new ApiError(res.status, detail)
  }
  return (await res.json()) as T
}

/** Download a file with the session attached (a plain <a href> cannot send it). */
async function download(path: string, filename: string): Promise<void> {
  const res = await fetch(`${BASE}${path}`, { headers: authHeaders() })
  if (res.status === 401) clearSession()
  if (!res.ok) throw new ApiError(res.status, `HTTP ${res.status}`)
  const url = URL.createObjectURL(await res.blob())
  try {
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
  } finally {
    URL.revokeObjectURL(url)
  }
}

function json(body: unknown): RequestInit {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }
}

function multipart(file: File): RequestInit {
  const form = new FormData()
  form.append('file', file)
  return { method: 'POST', body: form }
}

export const api = {
  draftRead: (year: number, revision?: number) => request<DraftState>(`/years/${year}/draft${revision ? `?revision=${revision}` : ''}`),
  draftCapture: (year: number) => request<{revision: number; digest: string}>(`/years/${year}/draft/capture`, json({})),
  draftPreview: (year: number, body: DraftCommand) => request<DraftPreview>(`/years/${year}/draft/preview`, json(body)),
  draftApply: (year: number, body: DraftApply) => request<{revision: number; digest: string}>(`/years/${year}/draft/apply`, json(body)),
  draftEvaluate: (year: number, revision: number, note: string) => request<DraftEvaluation>(`/years/${year}/draft/evaluate/${encodeURIComponent(note)}?revision=${revision}`),
  referenceCatalog: () => request<ReferenceCatalogData>('/reference-catalog'),
  downloadReferenceCatalog: () => download('/reference-catalog/export', 'aram-reference-topics.xlsx'),
  downloadLedger: (yearId: number, sample: boolean) => download(`/years/${yearId}/ledger-template?sample=${sample}`, sample ? 'aram-ledger-synthetic.xlsx' : 'aram-ledger-template.xlsx'),
  previewLedger: (yearId: number, file: File) => request<LedgerPreview>(`/years/${yearId}/ledger-preview`, multipart(file)),
  uploadLedgerStrict: (yearId: number, file: File) => {
    const form = new FormData(); form.append('file', file); form.append('strict', 'true')
    return request<LedgerImportResult>(`/years/${yearId}/ledger`, { method: 'POST', body: form })
  },
  listPeriods: () => request<{ periods: (CompanyResult & { company_name: string })[] }>('/periods'),
  createCompany: (code: string, name: string, year: number) =>
    request<CompanyResult>('/companies', json({ code, name, year })),

  uploadLedger: (yearId: number, file: File) =>
    request<LedgerImportResult>(`/years/${yearId}/ledger`, multipart(file)),

  createNote: (
    yearId: number,
    noteNumber: string,
    title: string,
    statement: string,
    section: string,
    role?: NoteRole,
  ) =>
    request<NoteResult>(
      `/years/${yearId}/notes`,
      json({ note_number: noteNumber, title, statement, section, ...(role ? { role } : {}) }),
    ),

  createMapping: (yearId: number, accountCode: string, targetNoteId: number) =>
    request<MappingResult>(`/years/${yearId}/mappings`, json({ account_code: accountCode, target_note_id: targetNoteId })),

  buildStatements: (yearId: number) => request<BuildResult>(`/years/${yearId}/statements/build`, { method: 'POST' }),

  listStatements: (yearId: number) => request<StatementsResult>(`/years/${yearId}/statements`),

  analysis: (yearId: number, keys?: string, demo?: boolean) => {
    const params = new URLSearchParams()
    if (keys) params.set('keys', keys)
    if (demo) params.set('demo', 'true')
    const qs = params.toString()
    return request<AnalysisResult>(`/years/${yearId}/analysis${qs ? `?${qs}` : ''}`)
  },

  drillDown: (lineId: number) => request<DrillDownResult>(`/statement-lines/${lineId}/drilldown`),

  preflight: (yearId: number) => request<PreflightResult>(`/years/${yearId}/preflight`),

  approve: (yearId: number) => request<ApproveResult>(`/years/${yearId}/approve`, { method: 'POST' }),

  unknownAccounts: (yearId: number) => request<UnknownAccountsResult>(`/years/${yearId}/unknown-accounts`),

  downloadMappingTemplate: (yearId: number, sample: boolean) =>
    download(`/years/${yearId}/mapping-template?sample=${sample}`, sample ? 'aram-mappings-synthetic.xlsx' : 'aram-mappings-template.xlsx'),

  previewMappings: (yearId: number, file: File) =>
    request<MappingPreview>(`/years/${yearId}/mappings/preview`, multipart(file)),

  previewMappingSource: (yearId: number, file: File) =>
    request<MappingSourcePreview>(`/years/${yearId}/mapping-source/preview`, multipart(file)),

  confirmMappingSource: (
    yearId: number,
    file: File,
    previewId: string,
    fileSha256: string,
    requestKey: string,
  ) => {
    const form = new FormData()
    form.append('file', file)
    form.append('preview_id', previewId)
    form.append('file_sha256', fileSha256)
    form.append('request_key', requestKey)
    return request<MappingSourceVersionResult>(
      `/years/${yearId}/mapping-source/confirm`,
      { method: 'POST', body: form },
    )
  },

  listMappingSourceVersions: (yearId: number) =>
    request<MappingSourceVersionResult[]>(`/years/${yearId}/mapping-source/versions`),

  listMappingSourceEntries: (
    yearId: number,
    mappingVersionId: number,
    query = '',
    offset = 0,
    limit = 50,
  ) => {
    const params = new URLSearchParams({ q: query, offset: String(offset), limit: String(limit) })
    return request<MappingSourceEntriesPage>(
      `/years/${yearId}/mapping-source/versions/${mappingVersionId}/entries?${params}`,
    )
  },

  previewLedgerSource: (yearId: number, mappingVersionId: number, file: File) => {
    const form = new FormData()
    form.append('file', file)
    form.append('mapping_version_id', String(mappingVersionId))
    return request<LedgerSourcePreview>(`/years/${yearId}/ledger-source/preview`, {
      method: 'POST',
      body: form,
    })
  },

  confirmLedgerSource: (
    yearId: number,
    file: File,
    previewId: string,
    fileSha256: string,
    mappingVersionId: number,
    requestKey: string,
    acknowledgeWarnings: boolean,
  ) => {
    const form = new FormData()
    form.append('file', file)
    form.append('preview_id', previewId)
    form.append('file_sha256', fileSha256)
    form.append('mapping_version_id', String(mappingVersionId))
    form.append('request_key', requestKey)
    form.append('acknowledge_warnings', String(acknowledgeWarnings))
    return request<LedgerSourceVersionResult>(
      `/years/${yearId}/ledger-source/confirm`,
      { method: 'POST', body: form },
    )
  },

  listLedgerSourceVersions: (yearId: number) =>
    request<LedgerSourceVersionResult[]>(`/years/${yearId}/ledger-source/versions`),

  listLedgerSourceRows: (yearId: number, versionId: number, account: string, status: string, offset: number) => {
    const params = new URLSearchParams({ account, status, offset: String(offset), limit: '50' })
    return request<LedgerSourceRowsPage>(`/years/${yearId}/ledger-source/versions/${versionId}/rows?${params}`)
  },

  getLedgerBalanceTransfers: (yearId: number, versionId: number, rowId: number) =>
    request<LedgerBalanceTransfersPage>(
      `/years/${yearId}/ledger-source/versions/${versionId}/rows/${rowId}/transfers`,
    ),

  createLedgerBalanceTransfer: (
    yearId: number,
    versionId: number,
    rowId: number,
    body: CreateLedgerBalanceTransfer,
  ) =>
    request<LedgerBalanceTransferResult>(
      `/years/${yearId}/ledger-source/versions/${versionId}/rows/${rowId}/transfers`,
      json(body),
    ),


  importMappingsStrict: (yearId: number, file: File) =>
    request<MappingImportResult>(`/years/${yearId}/mappings/import-strict`, multipart(file)),

  importMappings: (yearId: number, file: File) =>
    request<MappingImportResult>(`/years/${yearId}/mappings/import`, multipart(file)),

  downloadMappings: (yearId: number) =>
    download(`/years/${yearId}/mappings/export`, `mappings-${yearId}.xlsx`),

  downloadStatements: (yearId: number, format: 'xlsx' | 'xlsx-print' | 'json' | 'docx' | 'pdf') =>
    download(`/years/${yearId}/statements/export?format=${format}`, `statements-${yearId}.${format === 'xlsx-print' ? 'xlsx' : format}`),

  listNotes: (yearId: number) =>
    request<{ notes: (NoteSummary & { role: NoteRole | null })[] }>(`/years/${yearId}/notes`),

  listMappings: (yearId: number) =>
    request<{ mappings: { mapping_id: number; account_code: string; target_note_id: number; mapping_type: string }[] }>(
      `/years/${yearId}/mappings`,
    ),

  updateNote: (
    yearId: number,
    noteId: number,
    patch: { title?: string; note_number?: string; statement?: string; section?: string; role?: NoteRole },
  ) =>
    request<{ note_id: number; note_number: string; title: string }>(`/years/${yearId}/notes/${noteId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    }),

  deleteNote: (yearId: number, noteId: number) =>
    request<{ deleted: number }>(`/years/${yearId}/notes/${noteId}`, { method: 'DELETE' }),

  deleteMapping: (yearId: number, mappingId: number) =>
    request<{ deleted: number }>(`/years/${yearId}/mappings/${mappingId}`, { method: 'DELETE' }),

  login: async (username: string, password: string): Promise<Identity> => {
    const res = await request<Identity & { token: string }>('/auth/login', json({ username, password }))
    const who: Identity = { username: res.username, display_name: res.display_name, role: res.role }
    setSession(res.token, who)
    return who
  },

  logout: async (): Promise<void> => {
    try {
      await request<{ logged_out: boolean }>('/auth/logout', { method: 'POST' })
    } finally {
      clearSession()
    }
  },

  me: () => request<Identity>('/auth/me'),

  bootstrapAdmin: (username: string, password: string) =>
    request<{ username: string; role: string }>('/users', json({ username, password })),

  createUser: (username: string, password: string, role: string) =>
    request<{ username: string; role: string }>('/users', json({ username, password, role })),

  auditVerify: () => request<{ chain_valid: boolean }>('/audit/verify'),

  lockYear: (yearId: number) =>
    request<{ year_id: number; status: string }>(`/years/${yearId}/lock`, { method: 'POST' }),

  requestReopen: (yearId: number, reason: string) =>
    request<{ request_id: number; status: string }>(`/years/${yearId}/reopen/request`, json({ reason })),

  approveReopen: (requestId: number) =>
    request<{ request_id: number; status: string }>(`/reopen/${requestId}/approve`, { method: 'POST' }),

  reopenYear: (yearId: number) =>
    request<{ year_id: number; status: string }>(`/years/${yearId}/reopen`, { method: 'POST' }),

  backup: (dest: string) =>
    request<{ dest: string; manifest: { audit_chain_valid: boolean } }>('/backup', json({ dest })),

  verifyBackup: (dest: string) =>
    request<{ valid: boolean; source_files: number; audit_entries: number }>('/backup/verify', json({ dest })),
}
