import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { UnknownAccount } from '../api/types'
import { faNumber, formatRial } from '../lib/format'

interface Props {
  yearId: number
  refreshKey?: number
}

export default function MappingPanel({ yearId, refreshKey = 0 }: Props) {
  const [queue, setQueue] = useState<UnknownAccount[]>([])
  const [noteNumber, setNoteNumber] = useState('')
  const [noteTitle, setNoteTitle] = useState('')
  const [statement, setStatement] = useState('BS')
  const [section, setSection] = useState('Assets')
  const [targetCode, setTargetCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const importRef = useRef<HTMLInputElement>(null)

  const refresh = useCallback(async () => {
    try {
      const res = await api.unknownAccounts(yearId)
      setQueue(res.accounts)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    }
  }, [yearId])

  useEffect(() => {
    void refresh()
  }, [refresh, refreshKey])

  async function mapAccount(code: string) {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const note = await api.createNote(yearId, noteNumber.trim(), noteTitle.trim(), statement, section)
      await api.createMapping(yearId, code, note.note_id)
      setMessage(`حساب ${code} به یادداشت ${noteNumber} نگاشت شد.`)
      await refresh()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function importMappings() {
    const file = importRef.current?.files?.[0]
    if (!file) return
    setBusy(true)
    setError(null)
    try {
      const res = await api.importMappings(yearId, file)
      setMessage(`${faNumber(res.created)} نگاشت و ${faNumber(res.notes_created)} یادداشت ایجاد شد.`)
      if (res.errors.length) setError(res.errors.join('؛ '))
      await refresh()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2>نگاشت حساب‌ها به یادداشت‌ها</h2>

      <div className="row">
        <label>
          شمارهٔ یادداشت
          <input value={noteNumber} onChange={(e) => setNoteNumber(e.target.value)} />
        </label>
        <label>
          عنوان یادداشت
          <input value={noteTitle} onChange={(e) => setNoteTitle(e.target.value)} />
        </label>
        <label>
          صورت مالی
          <select value={statement} onChange={(e) => setStatement(e.target.value)}>
            <option value="BS">ترازنامه</option>
            <option value="IS">سود و زیان</option>
            <option value="CF">جریان‌های نقدی</option>
            <option value="EQ">حقوق مالکانه</option>
          </select>
        </label>
        <label>
          بخش
          <input value={section} onChange={(e) => setSection(e.target.value)} />
        </label>
      </div>

      <div className="row">
        <input ref={importRef} type="file" accept=".xlsx" />
        <button type="button" onClick={importMappings} disabled={busy}>
          درون‌ریزی نگاشت‌ها
        </button>
        <button type="button" onClick={() => void api.downloadMappings(yearId)} disabled={busy}>
          برون‌بری نگاشت‌ها
        </button>
      </div>

      {message && <p className="ok">{message}</p>}
      {error && <p className="error">{error}</p>}

      <h3>صف حساب‌های نگاشت‌نشده ({faNumber(queue.length)})</h3>
      <table>
        <thead>
          <tr>
            <th>کد حساب</th>
            <th>نام حساب</th>
            <th>مانده (ریال)</th>
            <th>ردیف‌ها</th>
            <th>عملیات</th>
          </tr>
        </thead>
        <tbody>
          {queue.map((acc) => (
            <tr key={acc.account_full_code}>
              <td className="mono">{acc.account_full_code}</td>
              <td>{acc.account_name}</td>
              <td className="num">{formatRial(acc.closing)}</td>
              <td className="num">{faNumber(acc.row_count)}</td>
              <td>
                <button
                  type="button"
                  disabled={busy || !noteNumber || !noteTitle}
                  onClick={() => {
                    setTargetCode(acc.account_full_code)
                    void mapAccount(acc.account_full_code)
                  }}
                >
                  نگاشت به یادداشت بالا
                </button>
                {targetCode === acc.account_full_code && <span className="muted"> ✓</span>}
              </td>
            </tr>
          ))}
          {queue.length === 0 && (
            <tr>
              <td colSpan={5} className="muted">
                حساب نگاشت‌نشده‌ای وجود ندارد.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </section>
  )
}
