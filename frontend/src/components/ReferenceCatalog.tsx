import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { ReferenceCatalogData } from '../api/types'
import { faNumber } from '../lib/format'

export default function ReferenceCatalog() {
  const [data, setData] = useState<ReferenceCatalogData | null>(null)
  const [search, setSearch] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    async function load() {
      try {
        const result = await api.referenceCatalog()
        if (active) { setData(result); setError(null) }
      } catch (err) { if (active) setError(err instanceof Error ? err.message : String(err)) }
    }
    void load()
    return () => { active = false }
  }, [attempt])
  async function download() {
    setBusy(true); setError(null)
    try { await api.downloadReferenceCatalog() }
    catch (err) { setError(err instanceof Error ? err.message : String(err)) }
    finally { setBusy(false) }
  }
  const normalized = (s: string) => s.normalize('NFKC').replaceAll('ي', 'ی').replaceAll('ك', 'ک').toLowerCase()
  const match = (s: string) => normalized(s).includes(normalized(search.trim()))
  return <details className="card">
    <summary>کتابخانهٔ سرفصل‌های مرجع ـ مستقل از شمارهٔ یادداشت</summary>
    <p>این مرحله فقط مرور مرجع است؛ فعال‌سازی گروهی، شماره‌گذاری و اتصال به زیر‌یادداشت هنوز ارائه نشده‌اند.</p>
    {error && <p role="alert">{error}</p>}
    <button type="button" onClick={() => setAttempt((n) => n + 1)}>دریافت دوبارهٔ فهرست</button>
    {data && <>
      <h3>{data.title}</h3><p>{data.profile}</p><p>{data.warning}</p>
      <p>{faNumber(data.coverage.root_headings)} سرفصل اصلی و {faNumber(data.coverage.named_children)} زیرعنوان نام‌دار ثبت شده؛ زیر‌یادداشت‌ها هنوز کامل نیستند.</p>
      <label>جست‌وجوی سرفصل مرجع<input value={search} onChange={(e) => setSearch(e.target.value)} /></label>
      <button type="button" disabled={busy} onClick={() => void download()}>دریافت فهرست مرجع Excel ـ فقط برای مرور</button>
      <p>ستون شمارهٔ تخصیصی خالی است. شمارهٔ بند منبع، شمارهٔ دورهٔ شما نیست. این فایل ورودی قالب قدیمی نگاشت نیست.</p>
      {Object.entries(data.groups).map(([key, label]) => {
        const roots = data.nodes.filter((n) => n.parent === null && n.group === key && (match(n.title) || data.nodes.some((c) => c.parent === n.key && match(c.title))))
        return roots.length > 0 && <section key={key}><h4>{label}</h4><ul>
          {roots.map((root) => <li key={root.key}><strong>{root.title}</strong> — صفحهٔ PDF {faNumber(root.source_page)}، نشانی منبع {root.source_label}
            <ul>{data.nodes.filter((child) => child.parent === root.key && (match(root.title) || match(child.title))).map((child) => <li key={child.key}>{child.title} — صفحهٔ PDF {faNumber(child.source_page)}، نشانی منبع {child.source_label}</li>)}</ul>
          </li>)}
        </ul></section>
      })}
    </>}
  </details>
}
