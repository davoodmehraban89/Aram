import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { ReferenceCatalogData } from '../api/types'
import { faNumber } from '../lib/format'

export default function ReferenceCatalog() {
  const [data, setData] = useState<ReferenceCatalogData | null>(null)
  const [search, setSearch] = useState('')
  const [navigation, setNavigation] = useState('')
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
  type Topic = ReferenceCatalogData['nodes'][number]
  const children = (key: string) => data?.nodes.filter((n) => n.parent === key) ?? []
  const matchesTree = (node: Topic): boolean => match(node.title) || children(node.key).some(matchesTree)
  const inNavigation = (key: string): boolean => key === navigation || Boolean(data?.navigation.some((n) => n.key === key && n.parent && inNavigation(n.parent)))
  const path = (key: string): string => {
    const entry = data?.navigation.find((n) => n.key === key)
    return entry ? (entry.parent ? `${path(entry.parent)} / ${entry.title}` : entry.title) : key
  }
  const kinds: Record<string, string> = {note: 'سرفصل یادداشت', disclosure: 'افشا / زیرعنوان', table_component: 'جزء جدول ـ نه مقصد نگاشت', table_axis: 'محور جدول ـ نه مقصد نگاشت'}
  function topic(node: Topic, ancestorMatched = false): React.ReactNode {
    const matched = ancestorMatched || match(node.title)
    return <li key={node.key} data-topic-key={node.key}><strong>{node.title}</strong> — {kinds[node.kind]} — صفحهٔ PDF {faNumber(node.source_page)}، نشانی منبع {node.source_label}
      {node.aggregation !== 'not_specified' && <small> — نمای مستقل؛ جمع‌پذیری خودکار ندارد</small>}
      <ul>{children(node.key).filter((child) => matched || matchesTree(child)).map((child) => topic(child, matched))}</ul>
    </li>
  }
  const roots = data?.nodes.filter((n) => n.parent === null && (!navigation || n.navigation_keys.some(inNavigation)) && matchesTree(n)) ?? []
  return <details className="card">
    <summary>کتابخانهٔ سرفصل‌های مرجع ـ مستقل از شمارهٔ یادداشت</summary>
    <p>این مرحله فقط مرور مرجع است؛ فعال‌سازی گروهی، شماره‌گذاری و اتصال به زیر‌یادداشت هنوز ارائه نشده‌اند.</p>
    {error && <p role="alert">{error}</p>}
    <button type="button" onClick={() => setAttempt((n) => n + 1)}>دریافت دوبارهٔ فهرست</button>
    {data && <>
      <h3>{data.title}</h3><p>{data.profile}</p><p>{data.warning}</p>
      <p>{faNumber(data.coverage.root_headings)} سرفصل اصلی و {faNumber(data.coverage.named_children)} زیرعنوان نام‌دار ثبت شده؛ زیر‌یادداشت‌ها هنوز کامل نیستند.</p>
      <p>{faNumber(data.coverage.table_components)} جزء جدول و {faNumber(data.coverage.table_axes)} محور جدول؛ این اجزا زیر‌یادداشت شماره‌دار نیستند.</p>
      <p>{data.navigation_warning}</p>
      <label>مسیر مرور سرفصل‌ها
        <select aria-label="مسیر مرور سرفصل‌ها" value={navigation} onChange={(e) => setNavigation(e.target.value)}>
          <option value="">همهٔ سرفصل‌ها ـ هر شناسه فقط یک بار</option>
          {data.navigation.map((n) => <option key={n.key} value={n.key}>{path(n.key)}</option>)}
        </select>
      </label>
      <label>جست‌وجوی سرفصل مرجع<input value={search} onChange={(e) => setSearch(e.target.value)} /></label>
      <button type="button" disabled={busy} onClick={() => void download()}>دریافت فهرست مرجع Excel ـ فقط برای مرور</button>
      <p>ستون شمارهٔ تخصیصی خالی است. شمارهٔ بند منبع، شمارهٔ دورهٔ شما نیست. این فایل ورودی قالب قدیمی نگاشت نیست.</p>
      {roots.length === 0 && <p role="status">سرفصلی با این مسیر و عبارت پیدا نشد.</p>}
      {Object.entries(data.groups).map(([key, label]) => {
        const members = roots.filter((n) => n.group === key)
        return members.length > 0 && <section key={key}><h4>{label}</h4><ul>{members.map((node) => topic(node))}</ul></section>
      })}
    </>}
  </details>
}
