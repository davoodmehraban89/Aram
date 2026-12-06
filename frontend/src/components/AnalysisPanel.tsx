import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { AnalysisView } from '../api/types'
import { faNumber } from '../lib/format'

interface Props {
  yearId: number
  refreshKey: number
}

const LABELS: Record<string, string> = {
  cashflow: 'صورت جریان‌های نقدی',
  equity: 'تغییرات حقوق مالکانه',
}

function verdictText(identityOk: boolean | null): string {
  if (identityOk === true) return 'کنترل جمع‌بندی برقرار است'
  if (identityOk === false) return 'کنترل جمع‌بندی برقرار نیست'
  return 'کنترل جمع‌بندی ارزیابی نشده'
}

/**
 * Read-only view of the analysed statements (booklet 3.1 §3 Q8 part 2 / F1-02).
 *
 * An analysed statement needs documented owner inputs (cash-flow line
 * classification, equity movements). Until those are supplied the engine must not
 * invent figures, so this panel shows an explicit "not analysed yet" reason
 * rather than a zero — missing is not zero (§8 rule 13).
 */
export default function AnalysisPanel({ yearId, refreshKey }: Props) {
  const [views, setViews] = useState<AnalysisView[]>([])
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const res = await api.analysis(yearId)
      setViews(res.views)
      setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    }
  }, [yearId])

  useEffect(() => {
    void load()
  }, [load, refreshKey])

  return (
    <section className="card">
      <h2>صورت‌های تحلیلی</h2>
      {error !== null && <p className="error">{error}</p>}
      {views.map((view) => (
        <div key={view.key} className="analysis">
          <h3>{LABELS[view.key] ?? view.key}</h3>
          {!view.available ? (
            <p className="muted">{view.reason}</p>
          ) : (
            <>
              <p className={view.identity_ok === false ? 'error' : 'muted'}>
                {verdictText(view.identity_ok)}
              </p>
              {view.key === 'cashflow' && (
                <ul>
                  <li>خالص عملیاتی: {faNumber(view.payload.net_operating ?? 0)}</li>
                  <li>خالص سرمایه‌گذاری: {faNumber(view.payload.net_investing ?? 0)}</li>
                  <li>خالص تأمین مالی: {faNumber(view.payload.net_financing ?? 0)}</li>
                  <li>تغییر خالص نقد: {faNumber(view.payload.net_change ?? 0)}</li>
                  <li>موجودی نقد پایان دوره: {faNumber(view.payload.closing_cash ?? 0)}</li>
                </ul>
              )}
              {view.key === 'equity' && (
                <table>
                  <thead>
                    <tr>
                      <th>شرح</th>
                      <th>جمع</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(view.payload.rows ?? []).map((row) => (
                      <tr key={row.label}>
                        <td>{row.label}</td>
                        <td>{faNumber(row.total)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </>
          )}
        </div>
      ))}
    </section>
  )
}
