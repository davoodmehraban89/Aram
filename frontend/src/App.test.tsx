import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import App from './App'

vi.mock('./api/client', async () => {
  const actual = await vi.importActual<typeof import('./api/client')>('./api/client')
  return {
    ...actual,
    api: {
      createCompany: vi.fn(),
      uploadLedger: vi.fn(),
      unknownAccounts: vi.fn().mockResolvedValue({ count: 0, accounts: [] }),
      listStatements: vi.fn().mockResolvedValue({ statements: [], section_labels_fa: {} }),
      buildStatements: vi.fn(),
      drillDown: vi.fn(),
      preflight: vi.fn(),
      approve: vi.fn(),
      createNote: vi.fn(),
      createMapping: vi.fn(),
      importMappings: vi.fn(),
      exportMappingsUrl: (id: number) => `/api/v1/years/${id}/mappings/export`,
      exportStatementsUrl: (id: number, format: string) =>
        `/api/v1/years/${id}/statements/export?format=${format}`,
      listNotes: vi.fn().mockResolvedValue({ notes: [] }),
      listMappings: vi.fn().mockResolvedValue({ mappings: [] }),
      updateNote: vi.fn(),
      deleteNote: vi.fn(),
      deleteMapping: vi.fn(),
      login: vi.fn(),
      createUser: vi.fn(),
      auditVerify: vi.fn(),
      lockYear: vi.fn(),
      requestReopen: vi.fn(),
      approveReopen: vi.fn(),
      reopenYear: vi.fn(),
      backup: vi.fn(),
      verifyBackup: vi.fn(),
    },
  }
})

describe('App', () => {
  it('renders the Persian RTL workbench heading', () => {
    render(<App />)
    expect(screen.getByRole('heading', { name: /آرام — میز کار/ })).toBeInTheDocument()
  })

  it('shows the company setup form before a year exists', () => {
    render(<App />)
    expect(screen.getByRole('button', { name: 'ایجاد' })).toBeInTheDocument()
    expect(screen.queryByText('بارگذاری دفتر کل')).not.toBeInTheDocument()
  })
})
