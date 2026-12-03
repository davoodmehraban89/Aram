import type {
  ApproveResult,
  BuildResult,
  CompanyResult,
  DrillDownResult,
  LedgerImportResult,
  MappingImportResult,
  MappingResult,
  NoteResult,
  PreflightResult,
  StatementsResult,
  UnknownAccountsResult,
} from './types'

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
  const res = await fetch(`${BASE}${path}`, init)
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
  createCompany: (code: string, name: string, year: number) =>
    request<CompanyResult>('/companies', json({ code, name, year })),

  uploadLedger: (yearId: number, file: File) =>
    request<LedgerImportResult>(`/years/${yearId}/ledger`, multipart(file)),

  createNote: (yearId: number, noteNumber: string, title: string, statement: string, section: string) =>
    request<NoteResult>(`/years/${yearId}/notes`, json({ note_number: noteNumber, title, statement, section })),

  createMapping: (yearId: number, accountCode: string, targetNoteId: number) =>
    request<MappingResult>(`/years/${yearId}/mappings`, json({ account_code: accountCode, target_note_id: targetNoteId })),

  buildStatements: (yearId: number) => request<BuildResult>(`/years/${yearId}/statements/build`, { method: 'POST' }),

  listStatements: (yearId: number) => request<StatementsResult>(`/years/${yearId}/statements`),

  drillDown: (lineId: number) => request<DrillDownResult>(`/statement-lines/${lineId}/drilldown`),

  preflight: (yearId: number) => request<PreflightResult>(`/years/${yearId}/preflight`),

  approve: (yearId: number, actor: string) => request<ApproveResult>(`/years/${yearId}/approve`, json({ actor })),

  unknownAccounts: (yearId: number) => request<UnknownAccountsResult>(`/years/${yearId}/unknown-accounts`),

  importMappings: (yearId: number, file: File) =>
    request<MappingImportResult>(`/years/${yearId}/mappings/import`, multipart(file)),

  exportMappingsUrl: (yearId: number) => `${BASE}/years/${yearId}/mappings/export`,

  exportStatementsUrl: (yearId: number, format: 'xlsx' | 'json') =>
    `${BASE}/years/${yearId}/statements/export?format=${format}`,
}
