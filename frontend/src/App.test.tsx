import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'

vi.mock('./api/client', async () => {
  const actual = await vi.importActual<typeof import('./api/client')>('./api/client')
  return {
    ...actual,
    api: {
      listPeriods: vi.fn().mockResolvedValue({ periods: [] }), createCompany: vi.fn(),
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
      downloadMappings: vi.fn(),
      downloadStatements: vi.fn(),
      listNotes: vi.fn().mockResolvedValue({ notes: [] }),
      listMappings: vi.fn().mockResolvedValue({ mappings: [] }),
      updateNote: vi.fn(),
      deleteNote: vi.fn(),
      deleteMapping: vi.fn(),
      login: vi.fn(),
      logout: vi.fn(),
      me: vi.fn(),
      bootstrapAdmin: vi.fn(),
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

afterEach(() => {
  sessionStorage.clear()
  vi.clearAllMocks()
})

describe('App', () => {
  it('renders the Persian RTL workbench heading', async () => {
    render(<App />)
    expect(screen.getByRole('heading', { name: /آرام — میز کار/ })).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByText('در حال آماده‌سازی…')).not.toBeInTheDocument())
  })

  it('shows only the login screen without a session (R1)', async () => {
    render(<App />)
    expect(await screen.findByRole('button', { name: 'ورود' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'ایجاد' })).not.toBeInTheDocument()
    expect(screen.queryByText('بارگذاری دفتر کل')).not.toBeInTheDocument()
  })

  it('shows the company setup form once a real session exists (R1)', async () => {
    sessionStorage.setItem('aram.token', 'tok-1')
    const { api } = await import('./api/client')
    vi.mocked(api.me).mockResolvedValue({ username: 'root', display_name: 'root', role: 'admin' })
    render(<App />)
    expect(await screen.findByRole('button', { name: 'ایجاد' })).toBeInTheDocument()
    expect(screen.queryByText('بارگذاری دفتر کل')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'خروج' })).toBeInTheDocument()
  })
})
