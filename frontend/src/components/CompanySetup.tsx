import { useState } from 'react'
import { api, ApiError } from '../api/client'
import type { CompanyResult } from '../api/types'

interface Props {
  onCreated: (result: CompanyResult) => void
}

export default function CompanySetup({ onCreated }: Props) {
  const [code, setCode] = useState('')
  const [name, setName] = useState('')
  const [year, setYear] = useState('1404')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const result = await api.createCompany(code.trim(), name.trim(), Number(year))
      onCreated(result)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="card" onSubmit={submit}>
      <h2>شرکت و سال مالی</h2>
      <div className="row">
        <label>
          کد شرکت
          <input value={code} onChange={(e) => setCode(e.target.value)} required maxLength={64} />
        </label>
        <label>
          نام شرکت
          <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={256} />
        </label>
        <label>
          سال مالی
          <input
            value={year}
            onChange={(e) => setYear(e.target.value)}
            required
            inputMode="numeric"
            pattern="[0-9]+"
          />
        </label>
        <button type="submit" disabled={busy}>
          {busy ? 'در حال ایجاد…' : 'ایجاد'}
        </button>
      </div>
      {error && <p className="error">{error}</p>}
    </form>
  )
}
