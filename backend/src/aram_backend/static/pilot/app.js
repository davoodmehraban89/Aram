/* Aram Pilot Workbench — vanilla JS, RTL, no external dependencies. */
"use strict";

const API = "/api/v1/pilot";
const S = {
  meta: null,
  data: null,
  tab: "dashboard",
  filter: "all",
  search: "",
  editing: null,
  expanded: new Set(),
};

const $ = (sel) => document.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
));

function fmt(v) {
  if (v === null || v === undefined || v === "") return "—";
  let s = String(v);
  const neg = s.startsWith("-");
  if (neg) s = s.slice(1);
  let [i, d] = s.split(".");
  i = i.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  if (d) d = d.replace(/0+$/, "");
  return (neg ? "−" : "") + i + (d ? "." + d : "");
}
const isNeg = (v) => String(v ?? "").startsWith("-");
const numCell = (v) => `<td class="num${isNeg(v) ? " neg" : ""}">${fmt(v)}</td>`;

const STATUS_FA = {
  INCOMPLETE: "ناقص — پیش‌نویس کاری",
  COMPLETE_DRAFT: "کامل — نگاشت‌ها در انتظار تأیید",
  COMPLETE_APPROVED: "کامل — همهٔ نگاشت‌ها تأییدشده",
};

let toastTimer = null;
function toast(msg, kind = "") {
  const el = $("#toast");
  el.textContent = msg;
  el.className = `toast ${kind}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 4200);
}

async function api(path, opts = {}) {
  const res = await fetch(API + path, opts);
  let body = null;
  try { body = await res.json(); } catch { /* non-JSON */ }
  if (!res.ok) {
    const detail = body?.detail;
    const err = new Error(
      typeof detail === "string" ? detail : detail?.message || `خطای سرور (${res.status})`
    );
    err.issues = detail?.issues;
    throw err;
  }
  return body;
}

const actor = () => ($("#actor-input").value || "").trim();

/* ---------------- landing ---------------- */

function renderPolicy() {
  const m = S.meta;
  const grid = $("#policy-grid");
  const items = [];
  for (const st of m.rendered_statements) {
    for (const [sec, sign] of Object.entries(m.section_policy[st])) {
      items.push(`<div class="policy-item"><b>${esc(m.statement_labels_fa[st])}</b> / ${esc(m.section_labels_fa[sec] || sec)} <span class="mono">${sign > 0 ? "+" : "−"}</span></div>`);
    }
  }
  for (const st of m.deferred_statements) {
    items.push(`<div class="policy-item muted">${esc(m.statement_labels_fa[st])} — در نسخهٔ بعدی</div>`);
  }
  grid.innerHTML = items.join("");
}

function showIssues(err) {
  const panel = $("#issues-panel");
  if (!err.issues?.length) { toast(err.message, "error"); return; }
  $("#issues-message").textContent = err.message;
  $("#issues-table tbody").innerHTML = err.issues.map((i) =>
    `<tr><td>${esc(i.sheet)}</td><td class="num">${i.row}</td><td class="mono">${esc(i.field)}</td><td class="mono">${esc(i.code)}</td><td>${esc(i.message)}</td></tr>`
  ).join("");
  panel.classList.remove("hidden");
  panel.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function uploadFile(file) {
  $("#issues-panel").classList.add("hidden");
  $("#upload-progress").classList.remove("hidden");
  $("#upload-btn").disabled = true;
  try {
    const form = new FormData();
    form.append("file", file);
    const payload = await api("/sessions", { method: "POST", body: form });
    enterWorkspace(payload);
    toast("فایل پذیرفته شد؛ پیش‌بررسی بدون خطا بود.", "success");
  } catch (err) { showIssues(err); }
  finally {
    $("#upload-progress").classList.add("hidden");
    $("#upload-btn").disabled = false;
    $("#file-input").value = "";
  }
}

async function startDemo() {
  $("#issues-panel").classList.add("hidden");
  $("#demo-btn").disabled = true;
  try {
    const payload = await api("/demo", { method: "POST" });
    enterWorkspace(payload);
    toast("دموی ساختگی آماده شد؛ دو حساب نگاشت‌نشده منتظر شما هستند.", "success");
  } catch (err) { toast(err.message, "error"); }
  finally { $("#demo-btn").disabled = false; }
}

/* ---------------- workspace ---------------- */

function enterWorkspace(payload) {
  S.data = payload;
  S.tab = "dashboard";
  S.filter = "all";
  S.search = "";
  S.editing = null;
  S.expanded = new Set();
  $("#view-landing").classList.add("hidden");
  $("#view-workspace").classList.remove("hidden");
  $("#new-session-btn").classList.remove("hidden");
  $("#engine-version").textContent = payload.report.engine_version;
  renderAll();
  window.scrollTo({ top: 0 });
}

function leaveWorkspace() {
  S.data = null;
  $("#view-workspace").classList.add("hidden");
  $("#view-landing").classList.remove("hidden");
  $("#new-session-btn").classList.add("hidden");
}

function renderAll() {
  const { report, session } = S.data;
  const c = report.company;
  const sourceChip = session.source === "demo"
    ? `<span class="chip demo">دموی ساختگی — غیرواقعی</span>`
    : `<span class="chip mono">${esc(session.filename)}</span>`;
  $("#session-info").innerHTML = `
    <div class="session-meta">
      <span class="company-name">${esc(c.name)}</span>
      <span class="chip">کد ${esc(c.code)}</span>
      <span class="chip">سال مالی ${c.fiscal_year}</span>
      <span class="chip">${esc(c.unit || "واحد نامشخص")}</span>
      ${sourceChip}
    </div>`;
  $("#status-chip").innerHTML =
    `<span class="status-chip status-${report.status.label}">${STATUS_FA[report.status.label]}</span>`;

  const badge = $("#mapping-badge");
  const ex = report.coverage.exception_count;
  badge.textContent = ex;
  badge.className = `badge${ex === 0 ? " zero" : ""}`;

  document.querySelectorAll(".tab").forEach((t) =>
    t.classList.toggle("active", t.dataset.tab === S.tab));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
  const panel = $(`#tab-${S.tab}`);
  panel.classList.remove("hidden");
  ({ dashboard: renderDashboard, mapping: renderMapping, BS: renderBS, IS: renderIS, audit: renderAudit })[S.tab]();
}

/* ---------------- dashboard ---------------- */

function renderDashboard() {
  const { report } = S.data;
  const t = report.totals;
  const cov = report.coverage;
  const pct = cov.total_accounts ? Math.round((cov.mapped_accounts / cov.total_accounts) * 100) : 0;
  const totalCard = (label, value, hl = false) =>
    `<div class="total-card${hl ? " highlight" : ""}"><div class="label">${label}</div><div class="value${isNeg(value) ? " neg" : ""}">${fmt(value)}</div></div>`;

  const exceptions = report.exceptions.length ? `
    <div class="card" style="margin-top:16px">
      <h3 style="margin-top:0">صف استثنا (${report.exceptions.length})</h3>
      <div class="table-wrap"><table>
        <thead><tr><th>حساب</th><th>نام</th><th class="num">مانده پایان دوره</th><th>سطر منبع</th><th>علت</th><th></th></tr></thead>
        <tbody>${report.exceptions.map((e) => `
          <tr>
            <td class="mono">${esc(e.account_code)}</td><td>${esc(e.account_name)}</td>
            ${numCell(e.closing)}<td class="num">${e.source_row}</td>
            <td><span class="approval-chip approval-none">${esc(e.code)}</span> ${esc(e.details)}</td>
            <td><button class="btn small" data-action="goto-mapping" data-code="${esc(e.account_code)}">رسیدگی</button></td>
          </tr>`).join("")}
        </tbody></table></div>
    </div>` : `<div class="card" style="margin-top:16px"><b style="color:var(--green)">✓ هیچ استثنایی باقی نمانده است.</b></div>`;

  $("#tab-dashboard").innerHTML = `
    <div class="grid checks-grid">
      ${report.checks.map((ch) => `
        <div class="check-card ${ch.passed ? "pass" : "fail"}">
          <div class="check-name">${esc(ch.name_fa)}</div>
          <div class="check-state">${ch.passed ? "✓ قبول" : "✗ رد"}</div>
          ${ch.amount !== null ? `<div class="check-amount">${fmt(ch.amount)}</div>` : ""}
          <div class="check-details">${esc(ch.details)}</div>
        </div>`).join("")}
    </div>
    <div class="card">
      <b>پوشش نگاشت:</b> ${cov.mapped_accounts} از ${cov.total_accounts} حساب (${pct}٪)
      <div class="coverage-bar-wrap" style="margin-top:8px"><div class="coverage-bar" style="width:${pct}%"></div></div>
    </div>
    <div class="grid totals-grid">
      ${totalCard("جمع دارایی‌ها", t.assets)}
      ${totalCard("جمع بدهی‌ها", t.liabilities)}
      ${totalCard("حقوق مالکانه", t.equity)}
      ${totalCard("درآمدها", t.revenue)}
      ${totalCard("هزینه‌ها", t.expenses)}
      ${totalCard("سود (زیان) دوره", t.profit, true)}
    </div>
    ${exceptions}`;
}

/* ---------------- mapping ---------------- */

function filteredAccounts() {
  const q = S.search.trim();
  return S.data.accounts.filter((a) => {
    if (S.filter === "unmapped" && a.mapping) return false;
    if (S.filter === "unapproved" && a.mapping?.approval_status === "Approved") return false;
    if (S.filter === "conflict" && !a.conflict) return false;
    if (q && !(a.code.includes(q) || a.name.includes(q))) return false;
    return true;
  });
}

function mappingSummary(a) {
  if (a.conflict) return `<span class="approval-chip approval-none">تعارض نگاشت</span>`;
  if (!a.mapping) return `<span class="approval-chip approval-none">بدون نگاشت</span>`;
  const m = a.mapping;
  const note = S.data.notes.find((n) =>
    n.statement === m.statement && n.section === m.section &&
    n.note_number === m.note_number && n.subnote_code === m.subnote_code);
  const label = note ? `${note.note_number} — ${note.note_title}` : m.note_number;
  return `<span class="mono">${esc(m.statement)}/${esc(m.section)}</span> · ${esc(label)}
    <span class="approval-chip approval-${esc(m.approval_status)}">${esc(m.approval_status)}</span>`;
}

function editorHtml(a) {
  const m = a.mapping || {};
  return `<tr class="editor-row"><td colspan="6">
    <div class="editor-grid">
      <label>صورت مالی<select id="ed-statement"></select></label>
      <label>بخش<select id="ed-section"></select></label>
      <label>یادداشت / زیریادداشت<select id="ed-note" style="min-width:230px"></select></label>
      <label>وضعیت تأیید<select id="ed-approval">
        <option value="Draft">Draft</option><option value="Reviewed">Reviewed</option><option value="Approved">Approved</option>
      </select></label>
      <label>نام بازبین<input id="ed-reviewer" type="text" value="${esc(m.reviewer || actor())}" placeholder="برای Reviewed/Approved الزامی"></label>
      <div class="editor-actions">
        <button class="btn primary small" data-action="save-mapping" data-code="${esc(a.code)}">ثبت نگاشت</button>
        ${a.mapping ? `<button class="btn danger small" data-action="clear-mapping" data-code="${esc(a.code)}">حذف نگاشت</button>` : ""}
        <button class="btn ghost small" data-action="cancel-edit">انصراف</button>
      </div>
    </div>
  </td></tr>`;
}

function fillEditorSelects(a) {
  const m = a.mapping || {};
  const stSel = $("#ed-statement"), secSel = $("#ed-section"), noteSel = $("#ed-note");
  const statements = [...S.meta.rendered_statements, ...S.meta.deferred_statements];
  stSel.innerHTML = statements.map((st) =>
    `<option value="${st}"${st === (m.statement || "BS") ? " selected" : ""}>${esc(S.meta.statement_labels_fa[st])} (${st})</option>`).join("");
  const fillSections = () => {
    const st = stSel.value;
    const sections = S.meta.section_policy[st]
      ? Object.keys(S.meta.section_policy[st])
      : [...new Set(S.data.notes.filter((n) => n.statement === st).map((n) => n.section))];
    secSel.innerHTML = sections.map((sec) =>
      `<option value="${esc(sec)}"${sec === m.section ? " selected" : ""}>${esc(S.meta.section_labels_fa[sec] || sec)}</option>`).join("");
    fillNotes();
  };
  const fillNotes = () => {
    const options = S.data.notes.filter((n) => n.statement === stSel.value && n.section === secSel.value);
    noteSel.innerHTML = options.length
      ? options.map((n) => {
          const val = `${n.note_number}|${n.subnote_code}`;
          const sel = n.note_number === m.note_number && n.subnote_code === (m.subnote_code || "") ? " selected" : "";
          const label = `${n.note_number} — ${n.note_title}${n.subnote_code ? ` / ${n.subnote_code} ${n.subnote_title}` : ""}`;
          return `<option value="${esc(val)}"${sel}>${esc(label)}</option>`;
        }).join("")
      : `<option value="">— یادداشتی برای این بخش تعریف نشده —</option>`;
  };
  stSel.onchange = fillSections;
  secSel.onchange = fillNotes;
  fillSections();
  $("#ed-approval").value = m.approval_status || "Draft";
}

function updateMappingRows() {
  const tbody = $("#mapping-tbody");
  if (!tbody) return;
  const rows = [];
  for (const a of filteredAccounts()) {
    rows.push(`<tr>
      <td class="mono">${esc(a.code)}</td>
      <td>${esc(a.name)}</td>
      ${numCell(a.closing)}
      <td class="num">${a.source_row}</td>
      <td>${mappingSummary(a)}</td>
      <td><button class="btn small" data-action="edit-mapping" data-code="${esc(a.code)}">${a.mapping ? "ویرایش" : "تعیین مقصد"}</button></td>
    </tr>`);
    if (S.editing === a.code) rows.push(editorHtml(a));
  }
  tbody.innerHTML = rows.join("") || `<tr><td colspan="6" class="muted">حسابی با این فیلتر یافت نشد.</td></tr>`;
  if (S.editing) {
    const a = S.data.accounts.find((x) => x.code === S.editing);
    if (a) fillEditorSelects(a);
  }
}

function renderMapping() {
  $("#tab-mapping").innerHTML = `
    <div class="table-toolbar">
      <input type="search" id="map-search" placeholder="جستجوی کد یا نام حساب…" value="${esc(S.search)}">
      <select id="map-filter">
        <option value="all">همهٔ حساب‌ها</option>
        <option value="unmapped">بدون نگاشت</option>
        <option value="unapproved">تأییدنشده</option>
        <option value="conflict">دارای تعارض</option>
      </select>
      <span class="muted">${S.data.accounts.length} حساب · مانده‌ها بدهکار-مثبت · هر تغییر در ردّ ممیزی ثبت می‌شود</span>
    </div>
    <div class="table-wrap"><table>
      <thead><tr><th>کد حساب</th><th>نام حساب</th><th class="num">مانده پایان دوره</th><th>سطر منبع</th><th>مقصد نگاشت</th><th></th></tr></thead>
      <tbody id="mapping-tbody"></tbody>
    </table></div>`;
  $("#map-filter").value = S.filter;
  $("#map-search").oninput = (e) => { S.search = e.target.value; updateMappingRows(); };
  $("#map-filter").onchange = (e) => { S.filter = e.target.value; updateMappingRows(); };
  updateMappingRows();
}

async function saveMapping(code) {
  const noteVal = $("#ed-note").value;
  if (!noteVal) { toast("برای این بخش یادداشتی تعریف نشده است؛ مقصد دیگری انتخاب کنید.", "error"); return; }
  const [noteNumber, subnote] = noteVal.split("|");
  const approval = $("#ed-approval").value;
  const reviewer = $("#ed-reviewer").value.trim();
  if (approval !== "Draft" && !reviewer) {
    toast("برای وضعیت Reviewed/Approved نام بازبین الزامی است.", "error");
    return;
  }
  try {
    const payload = await api(`/sessions/${S.data.session.id}/mappings/${encodeURIComponent(code)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        statement: $("#ed-statement").value,
        section: $("#ed-section").value,
        note_number: noteNumber,
        subnote_code: subnote || "",
        approval_status: approval,
        reviewer,
        actor: actor(),
      }),
    });
    S.data = payload;
    S.editing = null;
    renderAll();
    toast(`نگاشت حساب ${code} ثبت شد.`, "success");
  } catch (err) { toast(err.message, "error"); }
}

async function clearMapping(code) {
  try {
    const payload = await api(
      `/sessions/${S.data.session.id}/mappings/${encodeURIComponent(code)}?actor=${encodeURIComponent(actor())}`,
      { method: "DELETE" });
    S.data = payload;
    S.editing = null;
    renderAll();
    toast(`نگاشت حساب ${code} حذف شد.`, "success");
  } catch (err) { toast(err.message, "error"); }
}

/* ---------------- statements ---------------- */

function renderStatement(code) {
  const { report } = S.data;
  const st = report.statements[code];
  const c = report.company;
  const sections = st.sections.map((sec) => `
    <div class="statement-section">
      <div class="section-head"><span>${esc(sec.label_fa)}</span><span class="note-total${isNeg(sec.total) ? " neg" : ""}">${fmt(sec.total)}</span></div>
      ${sec.lines.map((line) => {
        const key = `${code}|${sec.name}|${line.note_number}|${line.subnote_code}`;
        const open = S.expanded.has(key);
        const title = `${line.note_title}${line.subnote_code ? ` / ${line.subnote_code} ${line.subnote_title}` : ""}`;
        return `
          <div class="note-line" data-action="toggle-line" data-key="${esc(key)}">
            <span class="note-title"><span class="note-number">${esc(line.note_number)}</span>${esc(title)}
              <span class="muted">${open ? "▾" : "◂"} ${line.accounts.length} حساب</span></span>
            <span class="note-total${isNeg(line.total) ? " neg" : ""}">${fmt(line.total)}</span>
          </div>
          ${open ? `<div class="drill"><div class="table-wrap"><table>
            <thead><tr><th>کد</th><th>حساب</th><th class="num">مانده دفتر (بدهکار+)</th><th class="num">مبلغ نمایشی</th><th>سطر منبع</th><th>تأیید نگاشت</th></tr></thead>
            <tbody>${line.accounts.map((a) => `<tr>
              <td class="mono">${esc(a.code)}</td><td>${esc(a.name)}</td>
              ${numCell(a.closing)}${numCell(a.display)}<td class="num">${a.source_row}</td>
              <td><span class="approval-chip approval-${esc(a.approval_status)}">${esc(a.approval_status)}</span></td>
            </tr>`).join("")}</tbody></table></div></div>` : ""}`;
      }).join("") || `<div class="note-line muted">رقمی در این بخش منظور نشده است.</div>`}
    </div>`).join("");

  const grand = code === "BS"
    ? `<div class="statement-total"><span>جمع دارایی‌ها</span><span class="note-total">${fmt(report.totals.assets)}</span></div>
       <div class="statement-total"><span>جمع بدهی‌ها و حقوق مالکانه</span><span class="note-total">${fmt(report.totals.liabilities_and_equity)}</span></div>`
    : `<div class="statement-total"><span>سود (زیان) دوره</span><span class="note-total${isNeg(report.totals.profit) ? " neg" : ""}">${fmt(report.totals.profit)}</span></div>`;

  $(`#tab-${code}`).innerHTML = `
    <div class="statement-tools">
      <button class="btn small ghost" data-action="print">🖨 چاپ</button>
    </div>
    <div class="statement-paper">
      <div class="statement-head">
        <h2>${esc(st.label_fa)}</h2>
        <div class="sub">${esc(c.name)} — سال مالی ${c.fiscal_year} — به ${esc(c.unit || "واحد نامشخص")}</div>
        <span class="draft-watermark">${STATUS_FA[report.status.label]} · پیش‌نویس کاری، نه صورت مالی رسمی</span>
      </div>
      ${sections}
      ${grand}
      ${code === "BS" ? `<p class="muted">سود دوره (${fmt(report.totals.profit)}) در حقوق مالکانه از طریق معادلهٔ حسابداری کنترل می‌شود؛ کنترل کامل در داشبورد نمایش داده شده است.</p>` : ""}
    </div>`;
}
const renderBS = () => renderStatement("BS");
const renderIS = () => renderStatement("IS");

/* ---------------- audit & export ---------------- */

function renderAudit() {
  const { report, session, audit_trail: trail } = S.data;
  const prov = (k, v, mono = false) =>
    `<div class="prov-item"><div class="k">${k}</div><div class="v${mono ? " mono" : ""}">${esc(v)}</div></div>`;
  $("#tab-audit").innerHTML = `
    <div class="card" style="margin-bottom:16px">
      <h3 style="margin-top:0">شناسنامه و شواهد</h3>
      <div class="provenance-grid">
        ${prov("SHA-256 فایل ورودی", report.source_sha256, true)}
        ${prov("زمان ایجاد جلسه (UTC)", session.created_at, true)}
        ${prov("منبع", session.source === "demo" ? "دموی ساختگی (غیرواقعی)" : `فایل ${session.filename}`)}
        ${prov("نسخهٔ موتور", report.engine_version, true)}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap">
        <a class="btn primary" href="${API}/sessions/${session.id}/export.xlsx" download>⬇ دانلود خروجی اکسل (صورت‌ها + پوشش + کنترل‌ها + ردّ ممیزی)</a>
        <button class="btn danger" data-action="delete-session">حذف جلسه از حافظه</button>
      </div>
      <p class="muted">جلسه‌ها فقط در حافظهٔ سرور هستند و با راه‌اندازی مجدد پاک می‌شوند؛ سند ماندگار، همین خروجی اکسل است.</p>
    </div>
    <div class="card">
      <h3 style="margin-top:0">ردّ ممیزی تغییرات نگاشت (${trail.length})</h3>
      ${trail.length ? `<div class="table-wrap"><table>
        <thead><tr><th>زمان (UTC)</th><th>کاربر</th><th>حساب</th><th>اقدام</th><th>قبل</th><th>بعد</th></tr></thead>
        <tbody>${trail.map((e) => `<tr>
          <td class="mono">${esc(e.at)}</td><td>${esc(e.actor)}</td><td class="mono">${esc(e.account_code)}</td>
          <td>${esc(e.action)}</td><td class="mono">${esc(e.before)}</td><td class="mono">${esc(e.after)}</td>
        </tr>`).join("")}</tbody></table></div>`
      : `<p class="muted">هنوز تغییری در نگاشت‌ها ثبت نشده است.</p>`}
    </div>`;
}

async function deleteSession() {
  if (!confirm("جلسه از حافظهٔ سرور حذف شود؟ خروجی اکسلِ دانلودشده باقی می‌ماند.")) return;
  try {
    await api(`/sessions/${S.data.session.id}`, { method: "DELETE" });
    leaveWorkspace();
    toast("جلسه حذف شد.", "success");
  } catch (err) { toast(err.message, "error"); }
}

/* ---------------- events ---------------- */

document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-action]");
  if (!el) return;
  const { action, code, key } = el.dataset;
  if (action === "edit-mapping") { S.editing = code; updateMappingRows(); }
  else if (action === "cancel-edit") { S.editing = null; updateMappingRows(); }
  else if (action === "save-mapping") saveMapping(code);
  else if (action === "clear-mapping") clearMapping(code);
  else if (action === "goto-mapping") { S.tab = "mapping"; S.filter = "all"; S.search = code; S.editing = code; renderAll(); }
  else if (action === "toggle-line") { S.expanded.has(key) ? S.expanded.delete(key) : S.expanded.add(key); renderStatement(S.tab); }
  else if (action === "print") window.print();
  else if (action === "delete-session") deleteSession();
});

document.addEventListener("DOMContentLoaded", async () => {
  $("#actor-input").value = localStorage.getItem("aram-actor") || "";
  $("#actor-input").addEventListener("input", (e) => localStorage.setItem("aram-actor", e.target.value));
  $("#upload-btn").addEventListener("click", () => $("#file-input").click());
  $("#file-input").addEventListener("change", (e) => { if (e.target.files[0]) uploadFile(e.target.files[0]); });
  $("#demo-btn").addEventListener("click", startDemo);
  $("#new-session-btn").addEventListener("click", leaveWorkspace);
  $("#tabs").addEventListener("click", (e) => {
    const tab = e.target.closest(".tab");
    if (!tab || !S.data) return;
    S.tab = tab.dataset.tab;
    S.editing = null;
    renderAll();
  });
  try {
    S.meta = await api("/meta");
    renderPolicy();
  } catch (err) { toast("بارگذاری اطلاعات موتور ناموفق بود: " + err.message, "error"); }
});
