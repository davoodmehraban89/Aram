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
  rollforward: 'گردش ذخایر و مالیات',
  asset_matrix: 'ماتریس دارایی‌های ثابت',
  related_party: 'معاملات اشخاص وابسته',
  risk: 'ریسک نقدینگی و اعتباری',
  disclosure: 'اطلاعات تکمیلی (کارکنان/مالیاتی)',
  ppe: 'یادداشت‌های تفصیلی دارایی ثابت',
}

const OWNER_GATED = new Set(['rollforward', 'asset_matrix', 'related_party', 'risk', 'disclosure', 'ppe'])

/** Key figures per owner-gated analysis, in presentation order. */
const FIGURES: Record<string, [string, string][]> = {
  rollforward: [
    ['opening_mr', 'مانده ابتدای دوره'],
    ['closing_mr', 'مانده پایان دوره'],
  ],
  asset_matrix: [
    ['total_cost_mr', 'جمع بهای تمام‌شده'],
    ['total_dep_mr', 'جمع استهلاک'],
    ['total_book_value_mr', 'ارزش دفتری'],
  ],
  related_party: [
    ['receivable_mr', 'مانده دریافتنی'],
    ['payable_mr', 'مانده پرداختنی'],
    ['transferred_assets_mr', 'دارایی‌های منتقل‌شده'],
    ['services_mr', 'خدمات'],
  ],
  risk: [
    ['liquidity_total_mr', 'جمع سررسید بدهی‌ها'],
    ['credit_total_mr', 'جمع مطالبات اعتباری'],
  ],
  disclosure: [
    ['headcount_total_current', 'جمع کارکنان دوره'],
    ['headcount_total_prior', 'جمع کارکنان دوره قبل'],
    ['tax_grand_total_mr', 'جمع اختلافات مالیاتی'],
  ],
  ppe: [
    ['warehouse_total_current_mr', 'جمع انبار دوره'],
    ['warehouse_total_prior_mr', 'جمع انبار دوره قبل'],
    ['ownership_current_mr', 'مالکیت دوره'],
  ],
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
  const [demo, setDemo] = useState(false)

  const load = useCallback(async () => {
    try {
      const keys = ['cashflow', 'equity', ...(demo ? [...OWNER_GATED] : [])].join(',')
      const res = await api.analysis(yearId, keys, demo)
      setViews(res.views)
      setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    }
  }, [yearId, demo])

  useEffect(() => {
    void load()
  }, [load, refreshKey])

  return (
    <section className="card">
      <h2>صورت‌های تحلیلی</h2>
      <div className="row">
        <button type="button" onClick={() => setDemo((d) => !d)}>
          {demo ? 'بازگشت به نمای واقعی' : 'نمای نمایشی یادداشت‌های مالک'}
        </button>
        {demo && <span className="muted">دادهٔ نمایشی (TEST/DEMO) — مبنای سند رسمی نیست</span>}
      </div>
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
              {OWNER_GATED.has(view.key) && (
                <>
                  {view.payload.provenance === 'demo' && (
                    <p className="muted">منبع: دادهٔ نمایشی (TEST/DEMO)</p>
                  )}
                  <ul>
                    {(FIGURES[view.key] ?? []).map(([field, label]) => (
                      <li key={field}>
                        {label}: {faNumber(Number(view.payload[field] ?? 0))}
                      </li>
                    ))}
                  </ul>
                  {view.payload.provenance === 'demo' && (
                    <p className="error">این اعداد مبنای سند رسمی نیستند</p>
                  )}
                </>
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
