import { useState } from 'react'
import { api, ApiError } from '../api/client'

interface Props {
  yearId: number
}

export default function AdminPanel({ yearId }: Props) {
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [backupDest, setBackupDest] = useState('')
  const [reopenReason, setReopenReason] = useState('')
  const [lastRequestId, setLastRequestId] = useState<number | null>(null)

  async function run(fn: () => Promise<string>) {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      setMessage(await fn())
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2>مدیریت، ممیزی و پشتیبان‌گیری</h2>

      <>
          <div className="row">
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  const r = await api.auditVerify()
                  return r.chain_valid ? 'زنجیرهٔ ممیزی سالم است.' : 'زنجیرهٔ ممیزی مخدوش است!'
                })
              }
            >
              بررسی زنجیرهٔ ممیزی
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => run(async () => `سال قفل شد: ${(await api.lockYear(yearId)).status}`)}
            >
              قفل سال
            </button>
          </div>

          <div className="row">
            <label>
              دلیل بازگشایی
              <input value={reopenReason} onChange={(e) => setReopenReason(e.target.value)} />
            </label>
            <button
              type="button"
              disabled={busy || !reopenReason}
              onClick={() =>
                run(async () => {
                  const r = await api.requestReopen(yearId, reopenReason)
                  setLastRequestId(r.request_id)
                  return `درخواست بازگشایی ثبت شد (${r.request_id}).`
                })
              }
            >
              درخواست بازگشایی
            </button>
            <button
              type="button"
              disabled={busy || lastRequestId === null}
              onClick={() =>
                run(async () => {
                  if (lastRequestId === null) return ''
                  await api.approveReopen(lastRequestId)
                  const r = await api.reopenYear(yearId)
                  return `سال بازگشایی شد: ${r.status}`
                })
              }
            >
              تصویب و بازگشایی
            </button>
          </div>

          <div className="row">
            <label>
              مسیر پشتیبان
              <input value={backupDest} onChange={(e) => setBackupDest(e.target.value)} />
            </label>
            <button
              type="button"
              disabled={busy || !backupDest}
              onClick={() =>
                run(async () => {
                  const r = await api.backup(backupDest)
                  return `پشتیبان ساخته شد (زنجیرهٔ ممیزی: ${r.manifest.audit_chain_valid ? 'سالم' : 'مخدوش'}).`
                })
              }
            >
              پشتیبان‌گیری
            </button>
            <button
              type="button"
              disabled={busy || !backupDest}
              onClick={() =>
                run(async () => {
                  const r = await api.verifyBackup(backupDest)
                  return `پشتیبان ${r.valid ? 'سالم' : 'مخدوش'} است (${r.source_files} فایل، ${r.audit_entries} ممیزی).`
                })
              }
            >
              بررسی پشتیبان
            </button>
          </div>
      </>

      {message && <p className="ok">{message}</p>}
      {error && <p className="error">{error}</p>}
    </section>
  )
}
