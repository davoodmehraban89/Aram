import { useState } from 'react'
import { api, ApiError } from '../api/client'

/**
 * Login screen (R1, booklet 2.1). Nothing else in the workbench renders without a
 * server-side session. The first-admin form is shown only as an explicit opt-in:
 * the server accepts it while the database has zero users and answers 401 after
 * that, so the bootstrap cannot be repeated.
 */
export default function LoginPanel() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [bootstrap, setBootstrap] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      if (bootstrap) {
        await api.bootstrapAdmin(username.trim(), password)
      }
      await api.login(username.trim(), password)
      setPassword('')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card" aria-labelledby="login-title">
      <h2 id="login-title">{bootstrap ? 'ساخت نخستین مدیر' : 'ورود به آرام'}</h2>
      <p className="muted">
        برای دیدن و تغییر داده‌ها باید وارد شوید. هویت شما از نشستِ سمتِ سرور خوانده می‌شود.
      </p>
      <form className="row" onSubmit={submit}>
        <label>
          نام کاربری
          <input
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            required
          />
        </label>
        <label>
          گذرواژه
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={bootstrap ? 'new-password' : 'current-password'}
            minLength={bootstrap ? 8 : 1}
            required
          />
        </label>
        <button type="submit" disabled={busy}>
          {bootstrap ? 'ساخت مدیر و ورود' : 'ورود'}
        </button>
      </form>
      <button
        type="button"
        className="link"
        onClick={() => {
          setBootstrap((v) => !v)
          setError(null)
        }}
      >
        {bootstrap ? 'بازگشت به ورود' : 'نخستین اجراست؟ مدیر اول را بسازید'}
      </button>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}
