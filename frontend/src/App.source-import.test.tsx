import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { CompanyResult, LedgerSourceVersionResult, MappingSourceVersionResult } from './api/types'
import App from './App'

vi.mock('./api/client', async () => {
  const actual = await vi.importActual<typeof import('./api/client')>('./api/client')
  return {
    ...actual,
    api: {
      ...actual.api,
      me: vi.fn().mockResolvedValue({
        username: 'root',
        display_name: 'root',
        role: 'admin',
      }),
    },
  }
})

vi.mock('./components/CompanySetup', () => ({
  default: ({ onCreated }: { onCreated: (result: CompanyResult) => void }) => (
    <div>
      <button onClick={() => onCreated({
        company_id: 1,
        year_id: 1404,
        year: 1404,
        status: 'DRAFT',
      })}>create-1404</button>
      <button onClick={() => onCreated({
        company_id: 1,
        year_id: 1403,
        year: 1403,
        status: 'DRAFT',
      })}>create-1403</button>
    </div>
  ),
}))

vi.mock('./components/MappingSourceUpload', () => ({
  default: ({ onConfirmed }: { onConfirmed: (result: MappingSourceVersionResult) => void }) => (
    <button onClick={() => onConfirmed({} as MappingSourceVersionResult)}>
      confirm-mapping-source
    </button>
  ),
}))

vi.mock('./components/LedgerSourceUpload', () => ({
  default: ({
    refreshKey,
    onImported,
  }: {
    refreshKey: number
    onImported: (result: LedgerSourceVersionResult) => void
  }) => (
    <div data-testid="source-ledger" data-refresh={refreshKey}>
      <button onClick={() => onImported({} as LedgerSourceVersionResult)}>
        import-source-ledger
      </button>
    </div>
  ),
}))

vi.mock('./components/LedgerUpload', () => ({
  default: () => <div data-testid="legacy-ledger">legacy-ledger</div>,
}))
vi.mock('./components/MappingPanel', () => ({ default: () => null }))
vi.mock('./components/NotesManager', () => ({ default: () => null }))
vi.mock('./components/StatementView', () => ({ default: () => null }))
vi.mock('./components/AnalysisPanel', () => ({ default: () => null }))
vi.mock('./components/ApprovalPanel', () => ({ default: () => null }))
vi.mock('./components/AdminPanel', () => ({ default: () => null }))

afterEach(() => {
  sessionStorage.clear()
  vi.clearAllMocks()
})

describe('App source-import routing', () => {
  it('refreshes the 1404 ledger mapping list after mapping confirmation without resetting it after import', async () => {
    sessionStorage.setItem('aram.token', 'test-token')
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'create-1404' }))
    expect(screen.getByRole('button', { name: 'confirm-mapping-source' })).toBeInTheDocument()
    expect(screen.getByTestId('source-ledger')).toHaveAttribute('data-refresh', '0')

    fireEvent.click(screen.getByRole('button', { name: 'confirm-mapping-source' }))
    await waitFor(() =>
      expect(screen.getByTestId('source-ledger')).toHaveAttribute('data-refresh', '1'),
    )
    fireEvent.click(screen.getByRole('button', { name: 'import-source-ledger' }))
    expect(screen.getByTestId('source-ledger')).toHaveAttribute('data-refresh', '1')
  })

  it('keeps the legacy upload path for fiscal years other than 1404', async () => {
    sessionStorage.setItem('aram.token', 'test-token')
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'create-1403' }))
    expect(screen.getByTestId('legacy-ledger')).toBeInTheDocument()
    expect(screen.queryByTestId('source-ledger')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'confirm-mapping-source' })).not.toBeInTheDocument()
  })
})
