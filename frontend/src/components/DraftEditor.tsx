import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import { getIdentity } from '../api/session'
import type { DraftApply, DraftChange, DraftEvaluation, DraftPreview, DraftState } from '../api/types'

const initial: DraftChange = { operation: 'insert', note: 'new', parent: null, position: 0, number: '', title: '', statement: 'BS', section: 'Assets', renumber: false }
const labels = { child: 'زیریادداشت وابسته', formula: 'فرمول وابسته', mapping: 'نگاشت وابسته' }

export default function DraftEditor({ yearId }: {yearId: number}) {
  const key = `aram.draft.${getIdentity()?.username}.${yearId}`
  const [state, setState] = useState<DraftState | null>(null)
  const [change, setChange] = useState(initial)
  const [preview, setPreview] = useState<DraftPreview | null>(null)
  const [pending, setPending] = useState<DraftApply | null>(() => {
    try { return JSON.parse(sessionStorage.getItem(key) ?? 'null') as DraftApply | null } catch { return null }
  })
  const [evaluation, setEvaluation] = useState<DraftEvaluation | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const alive = useRef(true)
  const sequence = useRef(0)
  useEffect(() => {
    alive.current = true
    const ticket = ++sequence.current
    api.draftRead(yearId).then(s => { if (alive.current && ticket === sequence.current) setState(s) })
      .catch(e => { if (alive.current && ticket === sequence.current) setError(String(e)) })
    return () => { alive.current = false }
  }, [yearId])

  async function act(fn: () => Promise<void>) {
    setError(''); setBusy(true)
    try { await fn() } catch (e) { if (alive.current) setError(String(e)) }
    finally { if (alive.current) setBusy(false) }
  }
  async function load(revision?: number) {
    const ticket = ++sequence.current
    const result = await api.draftRead(yearId, revision)
    if (alive.current && ticket === sequence.current) { setState(result); setPreview(null); setEvaluation(null) }
  }
  function edit(patch: Partial<DraftChange>) { setChange(c => ({ ...c, ...patch })); setPreview(null) }
  function release(command: DraftApply) {
    if (sessionStorage.getItem(key) === JSON.stringify(command)) sessionStorage.removeItem(key)
  }
  const previewable = state?.revision === state?.head
  const editable = state?.can_write && previewable
  const selected = state?.graph?.notes.find(n => n.id === change.note)
  const address = (id: string) => {
    const note = state?.graph.notes.find(n => n.id === id)
    const parent = state?.graph.notes.find(n => n.id === note?.parent)
    return note ? `${parent ? `${parent.number} / ` : ''}${note.number} — ${note.title}` : id
  }
  return <section className="card" aria-label="ویرایشگر پیش‌نویس">
    <h3>ویرایشگر نسخه‌دار پیش‌نویس</h3>
    <p>این ویرایش‌ها فقط پیش‌نویس هستند؛ خروجی مالی فعال تغییر نمی‌کند. شماره‌ها حفظ می‌شوند مگر شماره‌گذاری مجدد را صریح انتخاب کنید.</p>
    {error && <p role="alert">{error}</p>}
    {!state ? <p>در حال خواندن پیش‌نویس…</p> : !state.exists ? <><p>{state.can_capture === false ? 'ثبت اولیه برای این دوره یا نقش مجاز نیست.' : 'برای شروع، ثبت اولیه را صریح انجام دهید.'}</p><button disabled={busy || state.can_capture === false || getIdentity()?.role === 'reviewer'} onClick={() => void act(async () => { await api.draftCapture(yearId); if (alive.current) await load() })}>ثبت صریح پیش‌نویس از دوره</button></> : <>
      <p>نسخهٔ پیش‌نویس: <strong data-testid="draft-revision">{state.revision}</strong> · سرنسخه: {state.head}</p>
      <label>تاریخچهٔ پیش‌نویس <select aria-label="تاریخچهٔ پیش‌نویس" value={state.revision} disabled={busy || !!pending} onChange={e => void act(() => load(Number(e.target.value)))}>
        {state.history.map(h => <option key={h.revision} value={h.revision}>نسخه {h.revision}</option>)}
      </select></label>
      <details><summary>مقصدهای هویتی فرمول</summary>{state.graph.dependencies.map((d, i) => <p key={i} data-testid="draft-dependency"><code>{d.source_row}</code> ← {address(d.target_note)} · <code>{d.target_note}</code> / <code>{d.target_row}</code></p>)}</details>
      <ul>{state.graph.notes.map(n => <li key={n.id} data-testid="draft-note"><span>{address(n.id)}</span> <code>{n.id}</code> <button disabled={busy} onClick={() => void act(async () => { const result = await api.draftEvaluate(yearId, state.revision, n.id); if (alive.current) setEvaluation(result) })}>محاسبهٔ پیش‌نویس {n.title}</button></li>)}</ul>
      {evaluation && <section aria-label="محاسبهٔ پیش‌نویس"><h4>{evaluation.title}</h4>{evaluation.rows.map(r => <p key={r.row_identity}><code>{r.row_identity}</code> · {r.label} · <code>{r.formula}</code> = <output>{r.value}</output> ریال</p>)}</section>}
      {!editable && <p>ثبت برای این نسخه یا نقش مجاز نیست؛ در آخرین نسخه می‌توانید پیش‌نمایش بگیرید. فقط تهیه‌کننده یا مدیرِ دورهٔ پیش‌نویس می‌تواند ثبت کند.</p>}
      <fieldset disabled={busy || !!pending || !previewable}>
        <legend>عملیات پیش‌نویس</legend>
        <label>عملیات <select aria-label="عملیات پیش‌نویس" value={change.operation} onChange={e => edit({ operation: e.target.value as DraftChange['operation'] })}>
          <option value="insert">درج</option><option value="update">ویرایش</option><option value="move">جابه‌جایی</option><option value="delete">حذف</option>
        </select></label>
        {change.operation !== 'insert' && <label>یادداشت <select aria-label="یادداشت پیش‌نویس" value={selected?.id ?? ''} onChange={e => { const n = state.graph.notes.find(n => n.id === e.target.value); if (n) edit({ note: n.id, title: n.title, number: n.number, parent: n.parent, position: n.position, statement: n.statement as DraftChange['statement'], section: n.section }) }}><option value="">انتخاب کنید</option>{state.graph.notes.map(n => <option key={n.id} value={n.id}>{address(n.id)}</option>)}</select></label>}
        <label>والد (خالی یعنی ریشه) <select aria-label="والد پیش‌نویس" disabled={!['insert', 'move'].includes(change.operation)} value={change.parent ?? ''} onChange={e => edit({ parent: e.target.value || null })}><option value="">ریشه</option>{state.graph.notes.filter(n => n.parent === null && n.id !== change.note).map(n => <option key={n.id} value={n.id}>{address(n.id)}</option>)}</select></label>
        <label>جایگاه از صفر <input aria-label="جایگاه پیش‌نویس" disabled={!['insert', 'move'].includes(change.operation)} type="number" min="0" max="1000" value={change.position} onChange={e => edit({ position: Number(e.target.value) })}/></label>
        <label>شماره <input aria-label="شمارهٔ پیش‌نویس" maxLength={32} value={change.number ?? ''} onChange={e => edit({ number: e.target.value })}/></label>
        <label>عنوان <input aria-label="عنوان پیش‌نویس" maxLength={512} value={change.title ?? ''} onChange={e => edit({ title: e.target.value })}/></label>
        <label>صورت مالی <select aria-label="صورت مالی پیش‌نویس" value={change.statement} onChange={e => edit({ statement: e.target.value as DraftChange['statement'] })}>{['BS','IS','CF','EQ'].map(t => <option key={t}>{t}</option>)}</select></label>
        <label>بخش <input aria-label="بخش پیش‌نویس" maxLength={64} value={change.section} onChange={e => edit({ section: e.target.value })}/></label>
        <label><input type="checkbox" checked={change.renumber} onChange={e => edit({ renumber: e.target.checked })}/>شماره‌گذاری مجدد فقط گروه انتخاب‌شده</label>
        <button onClick={() => void act(async () => { const result = await api.draftPreview(yearId, { revision: state.revision, digest: state.digest, change }); if (alive.current) setPreview(result) })}>پیش‌نمایش تغییرات</button>
      </fieldset>
      {preview && <section aria-label="پیش‌نمایش شماره‌گذاری"><h4>پیش‌نمایش شماره‌گذاری و وابستگی‌ها</h4>
        {preview.addresses.map(a => <p key={a.note}>{address(a.note)}: {a.before?.join(' / ') ?? 'جدید'} ← {a.after?.join(' / ') ?? 'حذف'}</p>)}
        <p>ردیف‌های فرمول متأثر: {preview.affected_formula_rows.join('، ') || 'هیچ‌کدام'}؛ نگاشت‌های متأثر: {preview.affected_mappings.join('، ') || 'هیچ‌کدام'}. مقصد هویتی فرمول حفظ می‌شود.</p>
        {preview.blockers.map((b, i) => <p key={i} role="alert">حذف مسدود است: {labels[b.kind]} · {b.identity} ← {b.target}</p>)}
      </section>}
      {(pending || (preview && !preview.blockers.length && editable)) && <button disabled={busy} onClick={() => void act(async () => {
        const command = pending ?? { revision: state.revision, digest: state.digest, change, request_key: crypto.randomUUID() }
        sessionStorage.setItem(key, JSON.stringify(command)); setPending(command)
        try {
          const result = await api.draftApply(yearId, command)
          release(command)
          if (alive.current) { setPending(null); await load(result.revision) }
        } catch (e) {
          // Only definitive validation/conflict rejection releases this command.
          // Network failures, 5xx and auth uncertainty retain the exact receipt.
          if (e instanceof ApiError && [409, 422, 413, 404].includes(e.status)) {
            release(command)
            if (alive.current) { setPending(null); setPreview(null); await load() }
          }
          throw e
        }
      })}>{pending ? 'تلاش مجدد همان درخواست ثبت' : 'تأیید و ثبت اتمی پیش‌نویس'}</button>}
      {pending && <p>رسید این درخواست تا پاسخ قطعی حفظ می‌شود؛ در خطای شبکه همان درخواست را تکرار کنید، نه یک ثبت تازه.</p>}
      <button disabled={busy} onClick={() => void act(() => load())}>بارگذاری آخرین نسخه</button>
    </>}
  </section>
}
