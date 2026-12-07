import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { DrillDownResult, Statement, StatementPeriod } from '../api/types'
import { faNumber, formatRial } from '../lib/format'
import DrillDown from './DrillDown'

interface Props {
  yearId: number
  refreshKey: number
}

export default function StatementView({ yearId, refreshKey }: Props) {
  const [statements, setStatements] = useState<Statement[]>([])
  const [active, setActive] = useState<string>('BS')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [unmapped, setUnmapped] = useState<string[]>([])
  const [downloading, setDownloading] = useState<Parameters<typeof api.downloadStatements>[1] | null>(null)
  const [downloadError, setDownloadError] = useState<string | null>(null)
  const [drill, setDrill] = useState<DrillDownResult | null>(null)

  const load = useCallback(async () => {
    try {
      const res = await api.listStatements(yearId)
      setStatements(res.statements)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    }
  }, [yearId])

  useEffect(() => {
    void load()
  }, [load, refreshKey])

  async function build() {
    setBusy(true)
    setError(null)
    try {
      const res = await api.buildStatements(yearId)
      setUnmapped(res.unmapped_accounts)
      await load()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function download(format: Parameters<typeof api.downloadStatements>[1]) {
    setDownloading(format)
    setDownloadError(null)
    try {
      await api.downloadStatements(yearId, format)
    } catch (err) {
      setDownloadError(`دریافت خروجی ناموفق بود: ${err instanceof ApiError ? err.message : String(err)}`)
    } finally {
      setDownloading(null)
    }
  }

  async function openDrill(lineId: number) {
    setError(null)
    try {
      setDrill(await api.drillDown(lineId))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    }
  }

  const current = statements.find((s) => s.type === active)
  const unmatched = current?.unmatched_comparative_lines ?? []
  const periodHeader = current?.lines.find((line) => line.periods)?.periods
  const hasPeriods = !!periodHeader || unmatched.length > 0
  const priorYear = periodHeader?.comparative.year ?? unmatched[0]?.comparative.year

  function priorCell(period: StatementPeriod | undefined) {
    const missing = period?.status === 'ambiguous_identity' ? 'تطبیق هویت مبهم است' : period?.status === 'missing_value' ? 'مبلغ موجود نیست' : 'منبع موجود نیست'
    return <>
      <span>{period?.status === 'available' && period.value_rial !== null ? formatRial(period.value_rial) : missing}</span>
      {period?.provenance && (
        <button type="button" onClick={() => void openDrill(period.provenance!.line_id)}>
          مشاهدهٔ منبع سال قبل
        </button>
      )}
    </>
  }

  return (
    <section className="card">
      <h2>صورت‌های مالی</h2>
      <div className="row">
        <button type="button" onClick={build} disabled={busy || downloading !== null}>
          {busy ? 'در حال ساخت…' : 'ساخت صورت‌های مالی'}
        </button>
        <button type="button" onClick={() => void download('xlsx')} disabled={busy || downloading !== null}>
          خروجی اکسل
        </button>
        <button type="button" onClick={() => void download('json')} disabled={busy || downloading !== null}>
          خروجی JSON
        </button>
        <button type="button" onClick={() => void download('docx')} disabled={busy || downloading !== null}>
          خروجی Word
        </button>
        <button type="button" onClick={() => void download('xlsx-print')} disabled={busy || downloading !== null}>
          خروجی چاپی اکسل
        </button>
        <button type="button" onClick={() => void download('pdf')} disabled={busy || downloading !== null}>
          خروجی PDF
        </button>
        <div className="tabs">
          {['BS', 'IS', 'CF', 'EQ'].map((t) => (
            <button
              key={t}
              type="button"
              className={active === t ? 'tab active' : 'tab'}
              onClick={() => setActive(t)}
            >
              {t}
            </button>
          ))}
        </div>
      </div>

      {downloading && <p role="status">در حال دریافت خروجی…</p>}
      {downloadError && <p className="error" role="alert">{downloadError}</p>}
      {unmapped.length > 0 && (
        <p className="error">حساب‌های نگاشت‌نشده: {unmapped.join('، ')}</p>
      )}
      {error && <p className="error">{error}</p>}

      {current ? (
        <table>
          {hasPeriods && <caption>مبنای ارقام: صورت ساخته‌شده؛ بدون ادعای تجدید ارائه</caption>}
          <thead>
            <tr>
              <th>ردیف</th>
              <th>شرح</th>
              <th>{periodHeader ? `جاری ${faNumber(periodHeader.current.year)} (ریال)` : 'مبلغ (ریال)'}</th>
              {hasPeriods && <th>مقایسه‌ای {priorYear !== undefined ? faNumber(priorYear) : ''} (ریال)</th>}
              <th>ریشه‌یابی</th>
            </tr>
          </thead>
          <tbody>
            {current.lines.map((line) => (
              <tr key={line.id}>
                <td className="num">{faNumber(line.line_order)}</td>
                <td>{line.label}</td>
                <td className="num">{formatRial(line.periods ? line.periods.current.value_rial : line.mapped_total)}</td>
                {hasPeriods && <td className="num">{priorCell(line.periods?.comparative)}</td>}
                <td>
                  <button type="button" onClick={() => void openDrill(line.id)}>
                    مشاهدهٔ منبع
                  </button>
                </td>
              </tr>
            ))}
            {unmatched.map((line, index) => (
              <tr key={`prior-${line.comparative.provenance?.line_id ?? index}`}>
                <td className="num">{faNumber(line.line_order)}</td>
                <td>{line.label} — ردیف سال قبل بدون تطبیق قطعی</td>
                <td>—</td>
                <td className="num">{priorCell(line.comparative)}</td>
                <td>منبع جاری موجود نیست</td>
              </tr>
            ))}
            {current.lines.length === 0 && unmatched.length === 0 && (
              <tr>
                <td colSpan={hasPeriods ? 5 : 4} className="muted">
                  این صورت هنوز ساخته نشده است.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      ) : (
        <p className="muted">صورتی برای نمایش وجود ندارد؛ ابتدا «ساخت صورت‌های مالی» را بزنید.</p>
      )}

      {drill && <DrillDown result={drill} onClose={() => setDrill(null)} />}
    </section>
  )
}
