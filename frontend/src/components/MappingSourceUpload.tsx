import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { MappingSourcePreview, MappingSourceVersionResult } from '../api/types'
import { faNumber } from '../lib/format'

interface Props {
  yearId: number
  onConfirmed: (result: MappingSourceVersionResult) => void
}

function requestKey(): string {
  return crypto.randomUUID()
}

export default function MappingSourceUpload({ yearId, onConfirmed }: Props) {
  const inputRef = useRef<HTMLInputElement>(null)
  const generationRef = useRef(0)
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<MappingSourcePreview | null>(null)
  const [versions, setVersions] = useState<MappingSourceVersionResult[]>([])
  const [receipt, setReceipt] = useState<MappingSourceVersionResult | null>(null)
  const [key, setKey] = useState(requestKey)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const refreshVersions = useCallback(async (generation: number) => {
    try {
      const result = await api.listMappingSourceVersions(yearId)
      if (generationRef.current === generation) setVersions(result)
    } catch (err) {
      if (generationRef.current === generation) {
        setError(err instanceof ApiError ? err.message : String(err))
      }
    }
  }, [yearId])

  useEffect(() => {
    const generation = generationRef.current + 1
    generationRef.current = generation
    setFile(null)
    setPreview(null)
    setReceipt(null)
    setVersions([])
    setBusy(false)
    setError(null)
    setKey(requestKey())
    if (inputRef.current) inputRef.current.value = ''
    void refreshVersions(generation)
    return () => {
      if (generationRef.current === generation) generationRef.current += 1
    }
  }, [yearId, refreshVersions])

  async function inspect() {
    if (!file) return
    const generation = generationRef.current
    setBusy(true)
    setError(null)
    setPreview(null)
    setReceipt(null)
    try {
      const result = await api.previewMappingSource(yearId, file)
      if (generationRef.current !== generation) return
      setPreview(result)
      setKey(requestKey())
    } catch (err) {
      if (generationRef.current === generation) {
        setError(err instanceof ApiError ? err.message : String(err))
      }
    } finally {
      if (generationRef.current === generation) setBusy(false)
    }
  }

  async function confirm() {
    if (!file || !preview?.can_confirm) return
    const generation = generationRef.current
    setBusy(true)
    setError(null)
    try {
      const result = await api.confirmMappingSource(
        yearId,
        file,
        preview.preview_id,
        preview.file_sha256,
        key,
      )
      if (generationRef.current !== generation) return
      setReceipt(result)
      await refreshVersions(generation)
      if (generationRef.current === generation) onConfirmed(result)
    } catch (err) {
      if (generationRef.current === generation) {
        setError(err instanceof ApiError ? err.message : String(err))
      }
    } finally {
      if (generationRef.current === generation) setBusy(false)
    }
  }

  return (
    <section className="card" aria-label="بارگذاری نگاشت مبنای ۱۴۰۴">
      <h2>بارگذاری نگاشت مبنای ۱۴۰۴</h2>
      <p>
        فایل XLSX دارای ۱۲ سرستون معتبر را بدون تبدیل انتخاب کنید. شیت Data
        پیش از ورود دفتر بررسی و نسخه‌بندی می‌شود.
      </p>
      <div className="row">
        <input
          aria-label="فایل اصلی نگاشت ۱۴۰۴"
          ref={inputRef}
          type="file"
          accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          disabled={busy}
          onChange={(event) => {
            const selected = event.target.files?.[0] ?? null
            setFile(selected)
            setPreview(null)
            setReceipt(null)
            setError(null)
            setKey(requestKey())
          }}
        />
        <button type="button" disabled={busy || !file} onClick={() => void inspect()}>
          {busy ? 'در حال بررسی…' : 'پیش‌نمایش شیت Data'}
        </button>
        <button
          type="button"
          disabled={busy || !preview?.can_confirm || !file}
          onClick={() => void confirm()}
        >
          {busy ? 'در حال ثبت…' : 'تأیید و ثبت نسخه'}
        </button>
      </div>

      {preview && (
        <div aria-label="نتیجه پیش‌نمایش نگاشت">
          <p>
            شیت {preview.sheet_name}؛ {faNumber(preview.source_row_count)} ردیف؛
            {faNumber(preview.source_column_count)} ستون؛
            {faNumber(preview.formula_cell_count)} فرمول واقعی.
            {preview.can_confirm ? ' آمادهٔ تأیید' : ' دارای خطا؛ تأیید مسدود است'}
          </p>
          <p><small>SHA-256 فایل: {preview.file_sha256}</small></p>
          {preview.duplicate_key_group_count > 0 && (
            <p role="status">
              {faNumber(preview.duplicate_key_group_count)} گروه کلید تکراری؛
              تطابق چندمعنا در مرحلهٔ ورود دفتر صریحاً نمایش داده خواهد شد.
            </p>
          )}
          {preview.issues.map((item, index) => (
            <p role={item.blocking === false ? "status" : "alert"} key={index}>
              شیت {item.sheet}، ردیف {faNumber(item.row)}، ستون {item.column}: {item.reason}
            </p>
          ))}
          <table>
            <thead>
              <tr>
                <th>ردیف منبع</th>
                <th>حساب</th>
                <th>نوع</th>
                <th>T1</th>
                <th>T4</th>
                <th>یادداشت</th>
                <th>عنوان</th>
              </tr>
            </thead>
            <tbody>
              {preview.sample_rows.map((row) => (
                <tr key={row.source_row}>
                  <td>{faNumber(row.source_row)}</td>
                  <td>{row.account_code}</td>
                  <td>{row.entry_type}</td>
                  <td>{row.t1_code || '—'}</td>
                  <td>{row.t4_code || '—'}</td>
                  <td>{row.note_number || '—'}</td>
                  <td>{row.note_title || row.subnote_title || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p><small>نمایش حداکثر ۲۰ ردیف؛ بررسی روی کل فایل انجام شده است.</small></p>
        </div>
      )}

      {receipt && (
        <p className="ok">
          نسخهٔ {faNumber(receipt.version)} با {faNumber(receipt.row_count)} ردیف ثبت شد.
          {receipt.replayed ? ' رسید قبلی بازیابی شد و نسخهٔ دوم ساخته نشد.' : ''}
        </p>
      )}
      {versions.length > 0 && (
        <div aria-label="نسخه‌های نگاشت ثبت‌شده">
          <h3>نسخه‌های ثبت‌شده</h3>
          <ul>
            {versions.map((item) => (
              <li key={item.mapping_version_id}>
                نسخهٔ {faNumber(item.version)} — {faNumber(item.row_count)} ردیف —
                <small> {item.file_sha256}</small>
              </li>
            ))}
          </ul>
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
