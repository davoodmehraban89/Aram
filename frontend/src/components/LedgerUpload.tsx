import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { LedgerImportResult, LedgerPreview } from '../api/types'
import { faNumber } from '../lib/format'

interface Props {
  yearId: number
  onImported: (result: LedgerImportResult) => void
}

export default function LedgerUpload({ yearId, onImported }: Props) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [preview, setPreview] = useState<LedgerPreview | null>(null)
  useEffect(() => { setPreview(null); setResult(null); setError(null); if (inputRef.current) inputRef.current.value = '' }, [yearId])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<LedgerImportResult | null>(null)

  async function inspect() {
    const file = inputRef.current?.files?.[0]
    if (!file) return
    setBusy(true); setError(null); setPreview(null)
    try { setPreview(await api.previewLedger(yearId, file)) }
    catch (err) { setError(err instanceof ApiError ? err.message : String(err)) }
    finally { setBusy(false) }
  }
  async function download(sample: boolean) {
    setBusy(true); setError(null)
    try { await api.downloadLedger(yearId, sample) }
    catch (err) { setError(err instanceof Error ? err.message : String(err)) }
    finally { setBusy(false) }
  }
  async function upload() {
    const file = inputRef.current?.files?.[0]
    if (!file || !preview?.can_import) return
    setBusy(true)
    setError(null)
    try {
      const res = await api.uploadLedgerStrict(yearId, file)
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
        <button type="button" disabled={busy} onClick={() => void download(false)}>دانلود قالب خالی دفتر</button>
        <button type="button" disabled={busy} onClick={() => void download(true)}>دانلود نمونهٔ مصنوعی دفتر</button>
        <input aria-label="فایل دفتر کل" ref={inputRef} type="file" accept=".xlsx,.csv" disabled={busy} onChange={() => { setPreview(null); setResult(null); setError(null) }} />
        <button type="button" onClick={() => void inspect()} disabled={busy}>پیش‌نمایش دفتر</button>
        <button type="button" onClick={upload} disabled={busy || !preview?.can_import}>
          {busy ? 'در حال درون‌ریزی…' : 'درون‌ریزی'}
        </button>
      </div>
      {preview && <div aria-label="نتیجهٔ پیش‌نمایش">
        <p>{faNumber(preview.rows_for_year)} ردیف سال انتخابی؛ {preview.can_import ? 'آمادهٔ ثبت' : 'خطاها را پیش از ثبت اصلاح کنید'}</p>
        {preview.errors.map((item, index) => <p role="alert" key={index}>ردیف {faNumber(item.row)}: {item.reason}</p>)}
        <table><thead><tr><th>ردیف</th><th>حساب</th><th>نام</th><th>ماندهٔ ریال</th></tr></thead>
          <tbody>{preview.rows.map((item) => <tr key={item.row}><td>{faNumber(item.row)}</td><td>{item.account}</td><td>{item.name}</td><td>{item.closing}</td></tr>)}</tbody>
        </table><p>نمایش حداکثر ۲۰ ردیف؛ بررسی روی همهٔ ردیف‌ها انجام شده است.</p>
      </div>}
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
