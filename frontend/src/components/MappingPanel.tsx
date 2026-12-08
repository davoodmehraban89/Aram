import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { UnknownAccount, MappingPreview, NoteSummary } from '../api/types'
import { faNumber, formatRial } from '../lib/format'
import ReferenceCatalog from './ReferenceCatalog'

interface Props {
  yearId: number
  refreshKey?: number
}

export default function MappingPanel({ yearId, refreshKey = 0 }: Props) {
  const [existingNotes, setExistingNotes] = useState<NoteSummary[]>([])
  const [destinationId, setDestinationId] = useState('')
  const [preview, setPreview] = useState<MappingPreview | null>(null)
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
      const [res, notes] = await Promise.all([api.unknownAccounts(yearId), api.listNotes(yearId)])
      setQueue(res.accounts)
      setExistingNotes(notes.notes)
      setDestinationId((current) => notes.notes.some((note) => String(note.note_id) === current) ? current : String(notes.notes[0]?.note_id ?? ''))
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
      const note = destinationId
        ? { note_id: Number(destinationId), note_number: existingNotes.find((n) => n.note_id === Number(destinationId))?.note_number ?? '' }
        : await api.createNote(yearId, noteNumber.trim(), noteTitle.trim(), statement, section)
      await api.createMapping(yearId, code, note.note_id)
      setMessage(`حساب ${code} به یادداشت ${note.note_number} نگاشت شد.`)
      await refresh()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    setDestinationId('')
    setExistingNotes([])
    setPreview(null)
    setMessage(null)
    setError(null)
    if (importRef.current) importRef.current.value = ''
  }, [yearId, refreshKey])

  async function download(kind: 'blank' | 'sample' | 'current') {
    setBusy(true); setError(null)
    try {
      if (kind === 'current') await api.downloadMappings(yearId)
      else await api.downloadMappingTemplate(yearId, kind === 'sample')
    } catch (err) { setError(err instanceof Error ? err.message : String(err)) }
    finally { setBusy(false) }
  }

  async function inspect() {
    const file = importRef.current?.files?.[0]
    if (!file) return
    setBusy(true); setError(null); setPreview(null)
    try { setPreview(await api.previewMappings(yearId, file)) }
    catch (err) { setError(err instanceof Error ? err.message : String(err)) }
    finally { setBusy(false) }
  }

  async function importMappings() {
    const file = importRef.current?.files?.[0]
    if (!file || !preview?.can_import) return
    setBusy(true)
    setError(null)
    try {
      const res = await api.importMappingsStrict(yearId, file)
      setMessage(`${faNumber(res.created)} نگاشت و ${faNumber(res.notes_created)} یادداشت ایجاد شد.`)
      if (res.errors.length) setError(res.errors.join('؛ '))
      setPreview(null)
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
      <ReferenceCatalog />

      <label>مقصد نگاشت از یادداشت‌های دوره
        <select value={destinationId} onChange={(e) => setDestinationId(e.target.value)} disabled={busy}>
          <option value="">تعریف مقصد جدید ـ مسیر دستی فعلی</option>
          {existingNotes.map((note) => <option key={note.note_id} value={note.note_id}>{note.note_number} — {note.title} ({note.statement}/{note.section})</option>)}
        </select>
      </label>
      <p>برای اتصال چند حساب به یک یادداشت، همان مقصد موجود را انتخاب کنید؛ یادداشت دوباره ساخته نمی‌شود.</p>
      {!destinationId && <div className="row">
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
      </div>}

      <div className="row">
        <button type="button" disabled={busy} onClick={() => void download('blank')}>دانلود قالب خالی نگاشت</button>
        <button type="button" disabled={busy} onClick={() => void download('sample')}>دانلود نمونهٔ مصنوعی نگاشت</button>
        <input aria-label="فایل نگاشت" ref={importRef} type="file" accept=".xlsx" disabled={busy} onChange={() => { setPreview(null); setMessage(null); setError(null) }} />
        <button type="button" disabled={busy} onClick={() => void inspect()}>پیش‌نمایش نگاشت</button>
        <button type="button" onClick={importMappings} disabled={busy || !preview?.can_import}>
          درون‌ریزی نگاشت‌ها
        </button>
        <button type="button" onClick={() => void download('current')} disabled={busy}>
          برون‌بری نگاشت‌ها
        </button>
      </div>

      <details><summary>راهنمای فایل نگاشت</summary>
        <p>قالب و نمونه دارای شیت Guide و مشخصات دوره هستند. برای آموزش، ابتدا نمونهٔ دفتر را وارد کنید و سپس نمونهٔ نگاشت را بگیرید؛ داده‌ها کاملاً مصنوعی‌اند.</p>
        <p>کد کامل حساب را متنی بنویسید؛ شماره و عنوان یادداشت، نوع صورت، بخش و نوع نگاشت را مطابق راهنمای فایل وارد کنید. پیش‌نمایش هیچ داده‌ای ثبت نمی‌کند.</p>
        <p>این مسیر فقط افزودن است؛ ویرایش و حذف دسته‌ای هنوز پشتیبانی نمی‌شود. برون‌بری، فایل نگاشت‌های فعلی است. نمونه را روی دادهٔ واقعی اعمال نکنید.</p>
      </details>
      {preview && <div aria-label="نتیجهٔ پیش‌نمایش نگاشت">
        <p>{faNumber(preview.count)} ردیف؛ {preview.can_import ? 'آمادهٔ ثبت نگاشت' : 'خطاهای نگاشت را اصلاح کنید'}</p>
        {preview.errors.map((item, index) => <p role="alert" key={index}>{item.sheet}، ردیف {faNumber(item.row)}، ستون {item.column}: {item.reason}</p>)}
        <table><thead><tr><th>حساب</th><th>شماره یادداشت</th><th>عنوان</th><th>صورت</th><th>بخش</th><th>عملیات</th></tr></thead><tbody>
          {preview.rows.map((row) => <tr key={row.row}><td>{row.account_code}</td><td>{row.target_note_number}</td><td>{row.note_title}</td><td>{row.statement}</td><td>{row.section}</td><td>{row.action === 'keep' ? 'بدون تغییر' : 'افزودن'}</td></tr>)}
        </tbody></table><p>نمایش حداکثر ۲۰ ردیف؛ همهٔ ردیف‌ها بررسی شده‌اند.</p>
      </div>}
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
                  disabled={busy || (!destinationId && (!noteNumber || !noteTitle))}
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
