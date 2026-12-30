import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { LedgerSourceRowsPage } from '../api/types'
import PartialTransferPanel from './PartialTransferPanel'
import { faNumber, formatRial } from '../lib/format'

const labels: Record<string, string> = {
  matched: 'تطبیق یکتا',
  incomplete: 'نگاشت ناقص',
  unmatched: 'بدون مقصد',
  ambiguous: 'چند مقصد محتمل',
}

export default function LedgerSourceBrowser({ yearId, versionId }: { yearId: number; versionId: number }) {
  const [account, setAccount] = useState('')
  const [status, setStatus] = useState('')
  const [query, setQuery] = useState({ account: '', status: '', offset: 0 })
  const [page, setPage] = useState<LedgerSourceRowsPage | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    setPage(null)
    setError('')
    api.listLedgerSourceRows(yearId, versionId, query.account, query.status, query.offset)
      .then((result) => { if (active) setPage(result) })
      .catch((reason: unknown) => { if (active) setError(String(reason)) })
    return () => { active = false }
  }, [yearId, versionId, query])

  return (
    <section aria-label="مرور ردیف‌های ثبت‌شده">
      <h3>مرور ردیف‌های ثبت‌شده و مقصدها</h3>
      <form className="row" onSubmit={(event) => {
        event.preventDefault()
        setQuery({ account, status, offset: 0 })
      }}>
        <label>کد حساب<input value={account} onChange={(event) => setAccount(event.target.value)} /></label>
        <label>وضعیت نگاشت<select value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">همه</option>
          {Object.entries(labels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
        <button type="submit">جستجوی دفتر</button>
      </form>
      {error && <p role="alert" className="error">{error}</p>}
      {!page && !error && <p role="status">در حال دریافت ردیف‌ها…</p>}
      {page && (
        <>
          <p>سند منبع {faNumber(page.source_document_id)} — {page.filename} — نسخه نگاشت {faNumber(page.mapping_version_id)} — {faNumber(page.total)} ردیف</p>
          <p><small>SHA-256: {page.file_sha256}</small></p>
          <p>مقصدهای محتمل تخصیص قطعی نیستند؛ ردیف مبهم فقط یک مانده خام دارد.</p>
          <table>
            <thead><tr><th>ردیف</th><th>حساب و تفصیل</th><th>افتتاحیه</th><th>بدهکار</th><th>بستانکار</th><th>مانده</th><th>وضعیت</th><th>یادداشت و زیریادداشت</th><th>انتقال مانده</th></tr></thead>
            <tbody>
              {page.rows.map((row) => (
                <tr key={row.id}>
                  <td>{row.source_sheet}!{faNumber(row.source_row)}</td>
                  <td>{row.account_full_code} — {row.account_name}<div>{row.detail_codes.join(' / ')}</div></td>
                  <td>{formatRial(row.opening)}</td><td>{formatRial(row.debit)}</td><td>{formatRial(row.credit)}</td><td>{formatRial(row.closing)}</td>
                  <td>{labels[row.mapping_status] ?? row.mapping_status}</td>
                  <td>{row.candidates.length === 0 ? '—' : row.candidates.map((item) => (
                    <div key={item.id}>Data!{faNumber(item.source_row)} — {item.note_number} — {item.note_title} — {item.subnote_title}</div>
                  ))}</td>
                  <td>
                    {row.mapping_status === 'matched' && row.mapping_source_entry_id !== null ? (
                      <PartialTransferPanel
                        yearId={yearId}
                        versionId={versionId}
                        mappingVersionId={page.mapping_version_id}
                        row={row}
                      />
                    ) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {page.rows.length === 0 && <p>ردیفی با این فیلتر پیدا نشد.</p>}
          <div className="row">
            <button type="button" disabled={page.offset === 0} onClick={() => setQuery({ ...query, offset: Math.max(0, page.offset - page.limit) })}>صفحه قبل</button>
            <button type="button" disabled={page.offset + page.limit >= page.total} onClick={() => setQuery({ ...query, offset: page.offset + page.limit })}>صفحه بعد</button>
          </div>
        </>
      )}
    </section>
  )
}
