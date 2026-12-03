import { useState } from 'react'
import { api, ApiError } from '../api/client'
import type { ApproveResult, PreflightResult } from '../api/types'

interface Props {
  yearId: number
}

export default function ApprovalPanel({ yearId }: Props) {
  const [preflight, setPreflight] = useState<PreflightResult | null>(null)
  const [approveResult, setApproveResult] = useState<ApproveResult | null>(null)
  const [actor, setActor] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function runPreflight() {
    setBusy(true)
    setError(null)
    try {
      setPreflight(await api.preflight(yearId))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function approve() {
    setBusy(true)
    setError(null)
    try {
      setApproveResult(await api.approve(yearId, actor.trim()))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2>کنترل‌ها و تصویب</h2>
      <div className="row">
        <button type="button" onClick={runPreflight} disabled={busy}>
          اجرای کنترل‌ها
        </button>
        <label>
          تصویب‌کننده
          <input value={actor} onChange={(e) => setActor(e.target.value)} maxLength={128} />
        </label>
        <button type="button" onClick={approve} disabled={busy}>
          تصویب سال
        </button>
      </div>

      {preflight && (
        <div>
          <p className={preflight.can_approve ? 'ok' : 'error'}>
            {preflight.can_approve ? 'همهٔ کنترل‌های حیاتی قبول شدند.' : 'کنترل‌های حیاتی رد شدند — تصویب مسدود است.'}
          </p>
          <table>
            <thead>
              <tr>
                <th>کد</th>
                <th>شدت</th>
                <th>وضعیت</th>
                <th>پیام</th>
              </tr>
            </thead>
            <tbody>
              {preflight.controls.map((c) => (
                <tr key={c.code}>
                  <td className="mono">{c.code}</td>
                  <td>{c.severity}</td>
                  <td className={c.passed ? 'ok' : 'error'}>{c.passed ? 'قبول' : 'رد'}</td>
                  <td>{c.message_fa}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {approveResult && (
        <div>
          {approveResult.approved ? (
            <p className="ok">سال تصویب شد.</p>
          ) : (
            <div className="error">
              <p>تصویب مسدود شد:</p>
              <ul>
                {approveResult.blocking?.map((b) => (
                  <li key={b.code}>
                    {b.code}: {b.message_fa}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {error && <p className="error">{error}</p>}
    </section>
  )
}
