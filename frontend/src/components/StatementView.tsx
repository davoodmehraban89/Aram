import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { DrillDownResult, Statement } from '../api/types'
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

  async function openDrill(lineId: number) {
    setError(null)
    try {
      setDrill(await api.drillDown(lineId))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    }
  }

  const current = statements.find((s) => s.type === active)

  return (
    <section className="card">
      <h2>صورت‌های مالی</h2>
      <div className="row">
        <button type="button" onClick={build} disabled={busy}>
          {busy ? 'در حال ساخت…' : 'ساخت صورت‌های مالی'}
        </button>
        <button type="button" onClick={() => void api.downloadStatements(yearId, 'xlsx')} disabled={busy}>
          خروجی اکسل
        </button>
        <button type="button" onClick={() => void api.downloadStatements(yearId, 'json')} disabled={busy}>
          خروجی JSON
        </button>
        <button type="button" onClick={() => void api.downloadStatements(yearId, 'docx')} disabled={busy}>
          خروجی Word
        </button>
        <button type="button" onClick={() => void api.downloadStatements(yearId, 'xlsx-print')} disabled={busy}>
          خروجی چاپی اکسل
        </button>
        <button type="button" onClick={() => void api.downloadStatements(yearId, 'pdf')} disabled={busy}>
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

      {unmapped.length > 0 && (
        <p className="error">حساب‌های نگاشت‌نشده: {unmapped.join('، ')}</p>
      )}
      {error && <p className="error">{error}</p>}

      {current ? (
        <table>
          <thead>
            <tr>
              <th>ردیف</th>
              <th>شرح</th>
              <th>مبلغ (ریال)</th>
              <th>ریشه‌یابی</th>
            </tr>
          </thead>
          <tbody>
            {current.lines.map((line) => (
              <tr key={line.id}>
                <td className="num">{faNumber(line.line_order)}</td>
                <td>{line.label}</td>
                <td className="num">{formatRial(line.mapped_total)}</td>
                <td>
                  <button type="button" onClick={() => void openDrill(line.id)}>
                    مشاهدهٔ منبع
                  </button>
                </td>
              </tr>
            ))}
            {current.lines.length === 0 && (
              <tr>
                <td colSpan={4} className="muted">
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
