import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import type {
  LedgerSourcePreview,
  LedgerSourceVersionResult,
  MappingSourceVersionResult,
} from '../api/types'
import { faNumber, formatRial } from '../lib/format'
import LedgerSourceBrowser from './LedgerSourceBrowser'

interface Props {
  yearId: number
  refreshKey?: number
  onImported: (result: LedgerSourceVersionResult) => void
}

function newRequestKey(): string {
  return crypto.randomUUID()
}

const mappingStatusLabels: Record<string, string> = {
  matched: 'تطبیق یکتا',
  incomplete: 'نگاشت ناقص',
  unmatched: 'بدون مقصد',
  ambiguous: 'چند مقصد محتمل',
}

export default function LedgerSourceUpload({ yearId, refreshKey = 0, onImported }: Props) {
  const inputRef = useRef<HTMLInputElement>(null)
  const generationRef = useRef(0)
  const [mappingVersions, setMappingVersions] = useState<MappingSourceVersionResult[]>([])
  const [ledgerVersions, setLedgerVersions] = useState<LedgerSourceVersionResult[]>([])
  const [browseVersionId, setBrowseVersionId] = useState<number | null>(null)
  const [mappingVersionId, setMappingVersionId] = useState<number | ''>('')
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<LedgerSourcePreview | null>(null)
  const [receipt, setReceipt] = useState<LedgerSourceVersionResult | null>(null)
  const [acknowledged, setAcknowledged] = useState(false)
  const [requestKey, setRequestKey] = useState(newRequestKey)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const refreshVersions = useCallback(async (generation: number) => {
    try {
      const [mappings, ledgers] = await Promise.all([
        api.listMappingSourceVersions(yearId),
        api.listLedgerSourceVersions(yearId),
      ])
      if (generationRef.current !== generation) return
      setMappingVersions(mappings)
      setLedgerVersions(ledgers)
      setMappingVersionId((current) => current || mappings[0]?.mapping_version_id || '')
    } catch (err) {
      if (generationRef.current === generation) {
        setError(err instanceof Error ? err.message : String(err))
      }
    }
  }, [yearId])

  useEffect(() => {
    const generation = generationRef.current + 1
    generationRef.current = generation
    setMappingVersions([])
    setLedgerVersions([])
    setBrowseVersionId(null)
    setMappingVersionId('')
    setFile(null)
    setPreview(null)
    setReceipt(null)
    setAcknowledged(false)
    setRequestKey(newRequestKey())
    setBusy(false)
    setError(null)
    if (inputRef.current) inputRef.current.value = ''
    void refreshVersions(generation)
    return () => {
      if (generationRef.current === generation) generationRef.current += 1
    }
  }, [yearId, refreshKey, refreshVersions])

  async function inspect() {
    if (!file || mappingVersionId === '') return
    const generation = generationRef.current
    setBusy(true)
    setError(null)
    setPreview(null)
    setReceipt(null)
    setAcknowledged(false)
    try {
      const result = await api.previewLedgerSource(yearId, mappingVersionId, file)
      if (generationRef.current !== generation) return
      setPreview(result)
      setRequestKey(newRequestKey())
    } catch (err) {
      if (generationRef.current === generation) {
        setError(err instanceof Error ? err.message : String(err))
      }
    } finally {
      if (generationRef.current === generation) setBusy(false)
    }
  }

  async function confirm() {
    if (!file || !preview?.can_confirm || mappingVersionId === '') return
    if (preview.requires_acknowledgement && !acknowledged) return
    const generation = generationRef.current
    setBusy(true)
    setError(null)
    try {
      const result = await api.confirmLedgerSource(
        yearId,
        file,
        preview.preview_id,
        preview.file_sha256,
        mappingVersionId,
        requestKey,
        acknowledged,
      )
      if (generationRef.current !== generation) return
      setReceipt(result)
      await refreshVersions(generation)
      if (generationRef.current === generation) onImported(result)
    } catch (err) {
      if (generationRef.current === generation) {
        setError(err instanceof Error ? err.message : String(err))
      }
    } finally {
      if (generationRef.current === generation) setBusy(false)
    }
  }

  return (
    <section className="card" aria-label="ورود دفتر اصلی سال ۱۴۰۴">
      <h2>ورود دفتر اصلی سال ۱۴۰۴</h2>
      <p>
        فایل اصلی <b>source_1404.xlsx</b> را بدون تبدیل انتخاب کنید. ردیف‌های سال
        ۱۴۰۴ با نسخه مشخص نگاشت تطبیق داده می‌شوند؛ ردیف‌های ۱۴۰۳ فقط برای
        مقایسه گزارش می‌شوند و وارد دفتر سال ۱۴۰۴ نمی‌شوند.
      </p>

      <div className="row">
        <label>
          نسخه نگاشت تأییدشده
          <select
            aria-label="نسخه نگاشت مبنای ورود دفتر"
            value={mappingVersionId}
            disabled={busy || mappingVersions.length === 0}
            onChange={(event) => {
              setMappingVersionId(event.target.value ? Number(event.target.value) : '')
              setPreview(null)
              setReceipt(null)
              setAcknowledged(false)
              setRequestKey(newRequestKey())
            }}
          >
            <option value="">انتخاب نسخه نگاشت</option>
            {mappingVersions.map((item) => (
              <option key={item.mapping_version_id} value={item.mapping_version_id}>
                نسخه {faNumber(item.version)} — {faNumber(item.row_count)} ردیف
              </option>
            ))}
          </select>
        </label>
        <input
          ref={inputRef}
          aria-label="فایل اصلی دفتر ۱۴۰۴"
          type="file"
          accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          disabled={busy || mappingVersionId === ''}
          onChange={(event) => {
            setFile(event.target.files?.[0] ?? null)
            setPreview(null)
            setReceipt(null)
            setAcknowledged(false)
            setRequestKey(newRequestKey())
            setError(null)
          }}
        />
        <button
          type="button"
          disabled={busy || !file || mappingVersionId === ''}
          onClick={() => void inspect()}
        >
          {busy ? 'در حال بررسی…' : 'پیش‌نمایش کل دفتر'}
        </button>
        <button
          type="button"
          disabled={
            busy ||
            !file ||
            !preview?.can_confirm ||
            (preview.requires_acknowledgement && !acknowledged)
          }
          onClick={() => void confirm()}
        >
          {busy ? 'در حال ثبت…' : 'تأیید و ثبت نسخه دفتر'}
        </button>
      </div>

      {mappingVersions.length === 0 && (
        <p role="status">ابتدا فایل نگاشت ۱۴۰۴ را در بخش قبل بارگذاری و تأیید کنید.</p>
      )}

      {preview && (
        <div aria-label="نتیجه پیش‌نمایش دفتر ۱۴۰۴">
          <h3>نتیجه بررسی فایل اصلی</h3>
          <p>
            ردیف‌های ۱۴۰۴: {faNumber(preview.target_row_count)}؛ قابل ورود:{' '}
            {faNumber(preview.importable_row_count)}؛ دارای خطا و خارج از ورود:{' '}
            {faNumber(preview.skipped_row_count)}؛ ردیف‌های مقایسه‌ای ۱۴۰۳:{' '}
            {faNumber(preview.comparative_row_count)}؛ خطای مقایسه‌ای:{' '}
            {faNumber(preview.comparative_skipped_row_count)}؛ سال نامعتبر:{' '}
            {faNumber(preview.invalid_year_row_count)}.
          </p>
          <p>
            تطبیق یکتا: {faNumber(preview.mapping_counts.matched)}؛ ناقص:{' '}
            {faNumber(preview.mapping_counts.incomplete)}؛ بدون مقصد:{' '}
            {faNumber(preview.mapping_counts.unmatched)}؛ چندمقصدی:{' '}
            {faNumber(preview.mapping_counts.ambiguous)}؛ سلول‌های افزوده خارج از
            ۲۶ ستون: {faNumber(preview.extension_cell_count)}؛ فرمول‌های حفظ‌شده در ستون‌های اصلی:{' '}
            {faNumber(preview.formula_cell_count)}.
          </p>
          <p><small>SHA-256 فایل: {preview.file_sha256}</small></p>
          {!preview.can_confirm && (
            <p className="error" role="alert">
              فایل به علت ردیف‌های دارای سال نامعتبر یا نبود ردیف قابل ورود، قابل تأیید نیست.
            </p>
          )}

          {preview.requires_acknowledgement && (
            <label>
              <input
                type="checkbox"
                checked={acknowledged}
                disabled={busy || !preview.can_confirm}
                onChange={(event) => setAcknowledged(event.target.checked)}
              />
              ردیف‌های دارای خطا، داده‌های مقایسه‌ای ۱۴۰۳، نگاشت‌های ناقص، موارد بدون تطبیق یا چندتطبیقی،
              فرمول‌های ستون Z و سلول‌های خارج از ساختار را بررسی کردم و ثبت همین نسخه را تأیید می‌کنم.
            </label>
          )}

          {preview.sample_rows.length > 0 && (
            <>
              <h4>نمونه ردیف‌های قابل ورود و مقصد نگاشت</h4>
              <table>
                <thead>
                  <tr>
                    <th>ردیف</th>
                    <th>حساب</th>
                    <th>چهار سطح تفصیل</th>
                    <th>بدهکار (ریال)</th>
                    <th>مانده (ریال)</th>
                    <th>وضعیت مقصد</th>
                    <th>شماره یادداشت</th>
                    <th>عنوان یادداشت</th>
                    <th>زیریادداشت</th>
                  </tr>
                </thead>
                <tbody>
                  {preview.sample_rows.map((row) => (
                    <tr key={row.source_row}>
                      <td>{faNumber(row.source_row)}</td>
                      <td>{row.account_code} — {row.account_name}</td>
                      <td>{row.detail_codes.filter(Boolean).join(' / ') || '—'}</td>
                      <td>{formatRial(row.amounts.Debit)}</td>
                      <td>{formatRial(row.amounts.CLOSING)}</td>
                      <td>
                        {mappingStatusLabels[row.mapping.status] ?? row.mapping.status}
                        {row.mapping.candidate_source_rows.length > 0
                          ? ' · ردیف نگاشت ' + row.mapping.candidate_source_rows.map((value) => faNumber(value)).join('، ')
                          : ''}
                      </td>
                      <td>{row.mapping.note_number || '—'}</td>
                      <td>{row.mapping.note_title || '—'}</td>
                      <td>{row.mapping.subnote_title || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p><small>نمونهٔ حداکثر ۲۰ ردیف؛ شمارش و اعتبارسنجی روی کل فایل انجام شده است.</small></p>
            </>
          )}

          {preview.issue_rows.length > 0 && (
            <>
              <h4>ردیف‌های دارای خطا که وارد دفتر نمی‌شوند</h4>
              {preview.skipped_row_count > preview.issue_rows.length && (
                <p>نمایش محدود: {faNumber(preview.issue_rows.length)} از {faNumber(preview.skipped_row_count)} ردیف دارای خطا.</p>
              )}
              <table>
                <thead><tr><th>ردیف منبع</th><th>ستون</th><th>علت</th></tr></thead>
                <tbody>
                  {preview.issue_rows.flatMap((row) =>
                    row.issues.map((issue, index) => (
                      <tr key={row.source_row + '-' + issue.column + '-' + index}>
                        <td>{faNumber(row.source_row)}</td>
                        <td>{issue.column}</td>
                        <td>{issue.reason}</td>
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
            </>
          )}

          {preview.formula_samples.length > 0 && (
            <>
              <h4>فرمول‌های حفظ‌شده در ستون‌های اصلی</h4>
              <p>
                متن فرمول و مقدار ذخیره‌شده در فایل نگهداری می‌شوند؛ مقدار ذخیره‌شده
                فرمول برای محاسبه مالی استفاده نشده است.
              </p>
              <table>
                <thead>
                  <tr><th>ردیف</th><th>ستون</th><th>فرمول</th><th>مقدار ذخیره‌شده، غیرقطعی</th></tr>
                </thead>
                <tbody>
                  {preview.formula_samples.map((item, index) => (
                    <tr key={item.source_row + '-' + item.column + '-' + index}>
                      <td>{faNumber(item.source_row)}</td>
                      <td>{item.column}</td>
                      <td>{item.formula || (item.formula_type === 'shared' ? 'فرمول مشترک' : '—')}</td>
                      <td>{item.cached_value || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {preview.formula_cell_count > preview.formula_samples.length && (
                <p><small>
                  نمونهٔ حداکثر ۱۰۰ فرمول از {faNumber(preview.formula_cell_count)} فرمول ثبت شده است.
                </small></p>
              )}
            </>
          )}

          {preview.extension_samples.length > 0 && (
            <>
              <h4>سلول‌های خارج از ۲۶ ستون اصلی — بدون تفسیر به‌عنوان تفصیل پنجم</h4>
              {preview.extension_cell_count > preview.extension_samples.length && (
                <p>نمایش محدود: {faNumber(preview.extension_samples.length)} از {faNumber(preview.extension_cell_count)} سلول افزوده.</p>
              )}
              <table>
                <thead><tr><th>ردیف</th><th>ستون</th><th>مقدار</th><th>فرمول</th></tr></thead>
                <tbody>
                  {preview.extension_samples.map((item, index) => (
                    <tr key={index}>
                      <td>{faNumber(item.source_row)}</td>
                      <td>{item.column}</td>
                      <td>{item.value || '—'}</td>
                      <td>{item.formula || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      )}

      {receipt && (
        <p className="ok" role="status">
          نسخه دفتر {faNumber(receipt.version)} با {faNumber(receipt.row_count)} ردیف ثبت شد.
          {receipt.formula_cell_count > 0
            ? ' · فرمول‌های حفظ‌شده: ' + faNumber(receipt.formula_cell_count)
            : ''}
          {receipt.replayed ? ' رسید قبلی بازیابی شد و نسخه تکراری ساخته نشد.' : ''}
        </p>
      )}

      {ledgerVersions.length > 0 && (
        <div aria-label="نسخه‌های دفتر ثبت‌شده">
          <h3>تاریخچه نسخه‌های دفتر</h3>
          <ul>
            {ledgerVersions.map((item) => (
              <li key={item.ledger_source_version_id}>
                نسخه {faNumber(item.version)} — {faNumber(item.row_count)} ردیف ۱۴۰۴ —
                {faNumber(item.comparative_row_count)} ردیف مقایسه‌ای —
                خارج از ورود: {faNumber(item.skipped_row_count)} —{' '}
                تطبیق یکتا: {faNumber(item.mapping_counts.matched)}؛ ناقص: {faNumber(item.mapping_counts.incomplete)}؛ بدون مقصد: {faNumber(item.mapping_counts.unmatched)}؛ چندمقصدی: {faNumber(item.mapping_counts.ambiguous)} —{' '}
                فرمول‌های حفظ‌شده: {faNumber(item.formula_cell_count)} —
                <small> {item.file_sha256}</small>{' '}
                <button type="button" onClick={() => setBrowseVersionId(item.ledger_source_version_id)}>
                  مشاهده ردیف‌ها
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {browseVersionId !== null && (
        <LedgerSourceBrowser key={yearId + ':' + browseVersionId} yearId={yearId} versionId={browseVersionId} />
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
