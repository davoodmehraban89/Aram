import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '../api/client'
import { faNumber } from '../lib/format'

interface Props {
  yearId: number
  refreshKey: number
}

interface NoteRow {
  note_id: number
  note_number: string
  title: string
  statement: string
  section: string
}

interface MappingRow {
  mapping_id: number
  account_code: string
  target_note_id: number
  mapping_type: string
}

export default function NotesManager({ yearId, refreshKey }: Props) {
  const [notes, setNotes] = useState<NoteRow[]>([])
  const [mappings, setMappings] = useState<MappingRow[]>([])
  const [edits, setEdits] = useState<Record<number, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const [n, m] = await Promise.all([api.listNotes(yearId), api.listMappings(yearId)])
      setNotes(n.notes)
      setMappings(m.mappings)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    }
  }, [yearId])

  useEffect(() => {
    void load()
  }, [load, refreshKey])

  async function act(fn: () => Promise<unknown>, ok: string) {
    setError(null)
    setMessage(null)
    try {
      await fn()
      setMessage(ok)
      await load()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    }
  }

  const noteNumber = (id: number) => notes.find((n) => n.note_id === id)?.note_number ?? String(id)

  return (
    <section className="card">
      <h2>مدیریت یادداشت‌ها و نگاشت‌ها</h2>
      {message && <p className="ok">{message}</p>}
      {error && <p className="error">{error}</p>}

      <h3>یادداشت‌ها ({faNumber(notes.length)})</h3>
      <table>
        <thead>
          <tr>
            <th>شماره</th>
            <th>عنوان</th>
            <th>صورت/بخش</th>
            <th>عملیات</th>
          </tr>
        </thead>
        <tbody>
          {notes.map((n) => (
            <tr key={n.note_id}>
              <td className="mono">{n.note_number}</td>
              <td>
                <input
                  value={edits[n.note_id] ?? n.title}
                  onChange={(e) => setEdits((s) => ({ ...s, [n.note_id]: e.target.value }))}
                />
              </td>
              <td className="muted">
                {n.statement}/{n.section}
              </td>
              <td>
                <button
                  type="button"
                  onClick={() =>
                    act(
                      () => api.updateNote(yearId, n.note_id, { title: edits[n.note_id] ?? n.title }),
                      'عنوان یادداشت به‌روز شد.',
                    )
                  }
                >
                  ذخیره
                </button>{' '}
                <button
                  type="button"
                  onClick={() => act(() => api.deleteNote(yearId, n.note_id), 'یادداشت حذف شد.')}
                >
                  حذف
                </button>
              </td>
            </tr>
          ))}
          {notes.length === 0 && (
            <tr>
              <td colSpan={4} className="muted">
                یادداشتی وجود ندارد.
              </td>
            </tr>
          )}
        </tbody>
      </table>

      <h3>نگاشت‌ها ({faNumber(mappings.length)})</h3>
      <table>
        <thead>
          <tr>
            <th>کد حساب</th>
            <th>یادداشت مقصد</th>
            <th>نوع</th>
            <th>عملیات</th>
          </tr>
        </thead>
        <tbody>
          {mappings.map((m) => (
            <tr key={m.mapping_id}>
              <td className="mono">{m.account_code}</td>
              <td>{noteNumber(m.target_note_id)}</td>
              <td className="muted">{m.mapping_type}</td>
              <td>
                <button
                  type="button"
                  onClick={() => act(() => api.deleteMapping(yearId, m.mapping_id), 'نگاشت حذف شد.')}
                >
                  حذف
                </button>
              </td>
            </tr>
          ))}
          {mappings.length === 0 && (
            <tr>
              <td colSpan={4} className="muted">
                نگاشتی وجود ندارد.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </section>
  )
}
