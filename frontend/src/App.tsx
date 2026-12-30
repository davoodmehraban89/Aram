import { useEffect, useState, useSyncExternalStore } from 'react'
import { api } from './api/client'
import { getIdentity, getSnapshot, getToken, initLaunch, setIdentity, subscribe } from './api/session'
import type { CompanyResult } from './api/types'
import AdminPanel from './components/AdminPanel'
import ApprovalPanel from './components/ApprovalPanel'
import QuickGuide from './components/QuickGuide'
import CompanySetup from './components/CompanySetup'
import LedgerUpload from './components/LedgerUpload'
import LedgerSourceUpload from './components/LedgerSourceUpload'
import MappingSourceUpload from './components/MappingSourceUpload'
import LoginPanel from './components/LoginPanel'
import MappingPanel from './components/MappingPanel'
import NotesManager from './components/NotesManager'
import AnalysisPanel from './components/AnalysisPanel'
import StatementView from './components/StatementView'
import { faNumber } from './lib/format'

/**
 * Aram workbench: company/year setup -> ledger import -> mapping -> statements
 * with source drill-down -> controls and approval. RTL Persian UI; all data flows
 * through the relative /api/v1 backend (no runtime network).
 *
 * R1 (booklet 2.1): the whole workbench sits behind a real server-side session.
 * Without one, only the login screen renders.
 */
export default function App() {
  useSyncExternalStore(subscribe, getSnapshot)
  const identity = getIdentity()
  const [company, setCompany] = useState<CompanyResult | null>(null)
  const [statementRefresh, setStatementRefresh] = useState(0)
  const [mappingRefresh, setMappingRefresh] = useState(0)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    let alive = true
    void (async () => {
      try {
        await initLaunch()
        if (getToken()) setIdentity(await api.me())
      } catch {
        // No session (or launcher unavailable): the login screen handles it.
      } finally {
        if (alive) setReady(true)
      }
    })()
    return () => {
      alive = false
    }
  }, [])

  const header = (
    <header className="app-header">
      <h1>آرام — میز کار صورت‌های مالی</h1>
      {identity && (
        <div className="row">
          <span className="muted">
            {identity.display_name} ({identity.role})
          </span>
          <button type="button" onClick={() => void api.logout()}>
            خروج
          </button>
        </div>
      )}
      {company && (
        <p className="muted">
          سال مالی {faNumber(company.year)} · وضعیت {company.status}
        </p>
      )}
    </header>
  )

  if (!ready) {
    return (
      <main dir="rtl" lang="fa" className="app">
        {header}
        <p className="muted">در حال آماده‌سازی…</p>
      </main>
    )
  }

  if (!identity) {
    return (
      <main dir="rtl" lang="fa" className="app">
        {header}
        <QuickGuide topic="شروع" />
        <LoginPanel />
      </main>
    )
  }

  return (
    <main dir="rtl" lang="fa" className="app">
      {header}

      <QuickGuide topic="شروع" />
      <CompanySetup onCreated={setCompany} />

      {company && (
        <>
          {company.year === 1404 ? (
            <>
              <QuickGuide topic="نگاشت مبنا" />
              <MappingSourceUpload
                yearId={company.year_id}
                onConfirmed={() => {
                  setMappingRefresh((k) => k + 1)
                  setStatementRefresh((k) => k + 1)
                }}
              />
              <QuickGuide topic="دفتر" />
              <LedgerSourceUpload
                yearId={company.year_id}
                refreshKey={mappingRefresh}
                onImported={() => setStatementRefresh((k) => k + 1)}
              />
            </>
          ) : (
            <>
              <QuickGuide topic="دفتر" />
              <LedgerUpload
                yearId={company.year_id}
                onImported={() => setStatementRefresh((k) => k + 1)}
              />
            </>
          )}
          <QuickGuide topic="نگاشت حساب" />
          <MappingPanel yearId={company.year_id} refreshKey={statementRefresh} />
          <QuickGuide topic="یادداشت" />
          <NotesManager yearId={company.year_id} refreshKey={statementRefresh} />
          <QuickGuide topic="صورت" />
          <StatementView yearId={company.year_id} refreshKey={statementRefresh} />
          <QuickGuide topic="کنترل" />
          <AnalysisPanel yearId={company.year_id} refreshKey={statementRefresh} />
          <ApprovalPanel yearId={company.year_id} />
          <QuickGuide topic="مدیریت" />
          <AdminPanel yearId={company.year_id} />
        </>
      )}
    </main>
  )
}
