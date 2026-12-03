import { useState } from 'react'
import { api, ApiError } from '../api/client'

interface Props {
  yearId: number
}

interface Session {
  username: string
  role: string
}

export default function AdminPanel({ yearId }: Props) {
  const [session, setSession] = useState<Session | null>(null)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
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

  async function login(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const res = await api.login(username.trim(), password)
      setSession({ username: res.username, role: res.role })
      setPassword('')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  const actor = session?.username ?? ''

  return (
    <section className="card">
      <h2>مدیریت، ممیزی و پشتیبان‌گیری</h2>

      {!session ? (
        <form className="row" onSubmit={login}>
          <label>
            نام کاربری
            <input value={username} onChange={(e) => setUsername(e.target.value)} required />
          </label>
          <label>
            گذرواژه
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </label>
          <button type="submit" disabled={busy}>
            ورود
          </button>
        </form>
      ) : (
        <p className="ok">
          وارد شده: {session.username} ({session.role})
        </p>
      )}

      {session && (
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
              onClick={() => run(async () => `سال قفل شد: ${(await api.lockYear(yearId, actor)).status}`)}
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
                  const r = await api.requestReopen(yearId, reopenReason, actor)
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
                  await api.approveReopen(lastRequestId, actor)
                  const r = await api.reopenYear(yearId, actor)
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
                  const r = await api.backup(backupDest, actor)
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
                  const r = await api.verifyBackup(backupDest, actor)
                  return `پشتیبان ${r.valid ? 'سالم' : 'مخدوش'} است (${r.source_files} فایل، ${r.audit_entries} ممیزی).`
                })
              }
            >
              بررسی پشتیبان
            </button>
          </div>
        </>
      )}

      {message && <p className="ok">{message}</p>}
      {error && <p className="error">{error}</p>}
    </section>
  )
}
