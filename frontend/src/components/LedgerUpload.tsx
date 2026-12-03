import { useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { LedgerImportResult } from '../api/types'
import { faNumber } from '../lib/format'

interface Props {
  yearId: number
  onImported: (result: LedgerImportResult) => void
}

export default function LedgerUpload({ yearId, onImported }: Props) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<LedgerImportResult | null>(null)

  async function upload() {
    const file = inputRef.current?.files?.[0]
    if (!file) return
    setBusy(true)
    setError(null)
    try {
      const res = await api.uploadLedger(yearId, file)
      setResult(res)
      onImported(res)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2>بارگذاری دفتر کل</h2>
      <div className="row">
        <input ref={inputRef} type="file" accept=".xlsx,.xls,.csv" />
        <button type="button" onClick={upload} disabled={busy}>
          {busy ? 'در حال درون‌ریزی…' : 'درون‌ریزی'}
        </button>
      </div>
      {result && (
        <p className="ok">
          {faNumber(result.rows_for_year)} ردیف سال جاری از {faNumber(result.accounts_imported)} حساب
          درون‌ریزی شد (نسخهٔ {faNumber(result.import_version)}).
        </p>
      )}
      {error && <p className="error">{error}</p>}
    </section>
  )
}
