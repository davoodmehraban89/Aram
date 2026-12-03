import { useState } from 'react'
import type { CompanyResult } from './api/types'
import AdminPanel from './components/AdminPanel'
import ApprovalPanel from './components/ApprovalPanel'
import CompanySetup from './components/CompanySetup'
import LedgerUpload from './components/LedgerUpload'
import MappingPanel from './components/MappingPanel'
import NotesManager from './components/NotesManager'
import StatementView from './components/StatementView'
import { faNumber } from './lib/format'

/**
 * Aram workbench (Phase 5): company/year setup -> ledger import -> mapping ->
 * statements with source drill-down -> controls and approval. RTL Persian UI;
 * all data flows through the relative /api/v1 backend (no runtime network).
 */
export default function App() {
  const [company, setCompany] = useState<CompanyResult | null>(null)
  const [statementRefresh, setStatementRefresh] = useState(0)

  return (
    <main dir="rtl" lang="fa" className="app">
      <header className="app-header">
        <h1>آرام — میز کار صورت‌های مالی</h1>
        {company && (
          <p className="muted">
            سال مالی {faNumber(company.year)} · وضعیت {company.status}
          </p>
        )}
      </header>

      <CompanySetup onCreated={setCompany} />

      {company && (
        <>
          <LedgerUpload yearId={company.year_id} onImported={() => setStatementRefresh((k) => k + 1)} />
          <MappingPanel yearId={company.year_id} />
          <NotesManager yearId={company.year_id} refreshKey={statementRefresh} />
          <StatementView yearId={company.year_id} refreshKey={statementRefresh} />
          <ApprovalPanel yearId={company.year_id} />
          <AdminPanel yearId={company.year_id} />
        </>
      )}
    </main>
  )
}
