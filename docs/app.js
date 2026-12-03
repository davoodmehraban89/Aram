/* Aram Pilot Workbench — browser edition.
   Runs the exact, tested Python engine client-side via Pyodide. No server. */
"use strict";

const S = {
  meta: null, data: null, tab: "dashboard",
  filter: "all", search: "", noteSearch: "",
  statementView: "BS", expanded: new Set(),
  ready: false,
};
let PY = null, BRIDGE = null;

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
));
function fmt(v) {
  if (v === null || v === undefined || v === "") return "—";
  let s = String(v); const neg = s.startsWith("-"); if (neg) s = s.slice(1);
  let [i, d] = s.split("."); i = i.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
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
const APPROVAL_FA = { Draft: "پیش‌نویس", Reviewed: "بررسی‌شده", Approved: "تأییدشده" };

let toastTimer = null;
function toast(msg, kind = "") {
  const el = $("#toast"); el.textContent = msg; el.className = `toast ${kind}`;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.add("hidden"), 4200);
}

/* ---------------- engine bridge ---------------- */
function call(action, data = {}) {
  const resJson = BRIDGE.handle(action, JSON.stringify(data));
  const r = JSON.parse(resJson);
  if (!r.ok) { const e = new Error(r.error || "خطا"); e.issues = r.issues; e.status = r.status; throw e; }
  return r.data;
}
const actor = () => ($("#actor-input").value || "").trim();
const sid = () => S.data.session.id;
function applyPayload(p) { S.data = p; renderAll(); }

function bufToB64(buf) {
  const bytes = new Uint8Array(buf); let bin = ""; const CH = 0x8000;
  for (let i = 0; i < bytes.length; i += CH) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + CH));
  return btoa(bin);
}
function downloadB64(b64, filename) {
  const bin = atob(b64); const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
  const blob = new Blob([arr], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a"); a.href = url; a.download = filename;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

/* ---------------- boot ---------------- */
const PYODIDE_VERSION = "0.26.4";
const PYODIDE_BASES = [
  `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`,
  `https://unpkg.com/pyodide@${PYODIDE_VERSION}/`,
];
const VENDOR_WHEELS = ["et_xmlfile-2.0.0-py3-none-any.whl", "openpyxl-3.1.5-py2.py3-none-any.whl"];

function bootProgress(pct, msg) {
  $("#boot-progress").style.width = pct + "%";
  if (msg) $("#boot-status").textContent = msg;
}
function loadScript(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = src;
    s.onload = resolve;
    s.onerror = () => reject(new Error("بارگذاری اسکریپت ناموفق: " + src));
    document.head.appendChild(s);
  });
}
async function loadPyodideRuntime() {
  let lastErr = null;
  for (const base of PYODIDE_BASES) {
    try {
      if (typeof globalThis.loadPyodide !== "function") await loadScript(base + "pyodide.js");
      return await loadPyodide({ indexURL: base });
    } catch (err) { lastErr = err; }
  }
  throw lastErr || new Error("بارگذاری پایتون ناموفق بود.");
}
async function boot() {
  try {
    bootProgress(10, "در حال بارگذاری پایتون در مرورگر…");
    PY = await loadPyodideRuntime();
    bootProgress(45, "در حال نصب کتابخانهٔ اکسل…");
    const site = PY.runPython("import site; site.getsitepackages()[0]");
    for (const w of VENDOR_WHEELS) {
      const resp = await fetch(`vendor/${w}`);
      if (!resp.ok) throw new Error("بارگذاری کتابخانه ناموفق: " + w);
      PY.FS.writeFile(`/tmp/${w}`, new Uint8Array(await resp.arrayBuffer()));
      PY.runPython(`import zipfile; zipfile.ZipFile('/tmp/${w}').extractall('${site}')`);
    }
    bootProgress(70, "در حال بارگذاری موتور آرام…");
    PY.FS.mkdirTree("/pkg/aram_backend");
    const files = ["__init__.py", "pilot_workbook.py", "pilot_engine.py", "pilot_editing.py", "pilot_demo.py", "pilot_store.py"];
    for (const f of files) {
      const text = await (await fetch(`py/aram_backend/${f}`)).text();
      PY.FS.writeFile(`/pkg/aram_backend/${f}`, text);
    }
    const bridgeText = await (await fetch("bridge.py")).text();
    PY.FS.writeFile("/pkg/bridge.py", bridgeText);
    PY.runPython("import sys; sys.path.insert(0, '/pkg')");
    BRIDGE = PY.pyimport("bridge");
    bootProgress(95, "آماده‌سازی…");
    S.meta = call("meta");
    renderPolicy();
    S.ready = true;
    $("#upload-btn").disabled = false;
    $("#demo-btn").disabled = false;
    bootProgress(100, "آماده است");
    setTimeout(() => $("#boot").classList.add("hidden"), 350);
  } catch (err) {
    const el = $("#boot-error");
    el.classList.remove("hidden");
    el.textContent = "بارگذاری موتور ناموفق بود: " + (err?.message || err) +
      " — اتصال اینترنت را بررسی کنید و صفحه را دوباره بارگذاری کنید.";
    $("#boot-status").textContent = "خطا در بارگذاری";
  }
}

/* ---------------- landing ---------------- */
function renderPolicy() {
  const m = S.meta, items = [];
  for (const st of m.rendered_statements)
    for (const [sec, sign] of Object.entries(m.section_policy[st]))
      items.push(`<div class="policy-item"><b>${esc(m.statement_labels_fa[st])}</b> / ${esc(m.section_labels_fa[sec] || sec)} <span class="mono">${sign > 0 ? "+" : "−"}</span></div>`);
  for (const st of m.deferred_statements)
    items.push(`<div class="policy-item muted">${esc(m.statement_labels_fa[st])} — نسخهٔ بعدی</div>`);
  $("#policy-grid").innerHTML = items.join("");
}
function showIssues(err) {
  const panel = $("#issues-panel");
  if (!err.issues?.length) { toast(err.message, "error"); return; }
  $("#issues-message").textContent = err.message;
  $("#issues-table tbody").innerHTML = err.issues.map((i) =>
    `<tr><td>${esc(i.sheet)}</td><td class="num">${i.row}</td><td class="mono">${esc(i.field)}</td><td class="mono">${esc(i.code)}</td><td>${esc(i.message)}</td></tr>`).join("");
  panel.classList.remove("hidden");
  panel.scrollIntoView({ behavior: "smooth", block: "start" });
}
async function uploadFile(file) {
  $("#issues-panel").classList.add("hidden");
  $("#upload-progress").classList.remove("hidden"); $("#upload-btn").disabled = true;
  try {
    if (!file.name.toLowerCase().endsWith(".xlsx")) throw new Error("فقط فایل .xlsx پذیرفته می‌شود.");
    if (file.size > 25 * 1024 * 1024) throw new Error("حداکثر حجم مجاز ۲۵ مگابایت است.");
    const b64 = bufToB64(await file.arrayBuffer());
    enterWorkspace(call("upload", { filename: file.name, bytes_b64: b64 }));
    toast("فایل پذیرفته شد؛ پیش‌بررسی بدون خطا بود.", "success");
  } catch (err) { showIssues(err); }
  finally { $("#upload-progress").classList.add("hidden"); $("#upload-btn").disabled = false; $("#file-input").value = ""; }
}
function startDemo() {
  $("#issues-panel").classList.add("hidden"); $("#demo-btn").disabled = true;
  try {
    enterWorkspace(call("demo"));
    toast("دموی ساختگی آماده شد؛ دو حساب نگاشت‌نشده منتظر شما هستند.", "success");
  } catch (err) { toast(err.message, "error"); }
  finally { $("#demo-btn").disabled = false; }
}

/* ---------------- workspace ---------------- */
function enterWorkspace(payload) {
  S.data = payload; S.tab = "dashboard"; S.filter = "all"; S.search = "";
  S.noteSearch = ""; S.expanded = new Set();
  $("#view-landing").classList.add("hidden");
  $("#view-workspace").classList.remove("hidden");
  $("#tabbar").classList.remove("hidden");
  $("#new-session-btn").classList.remove("hidden");
  $("#engine-version").textContent = payload.report.engine_version;
  renderAll(); window.scrollTo({ top: 0 });
}
function leaveWorkspace() {
  S.data = null;
  $("#view-workspace").classList.add("hidden");
  $("#view-landing").classList.remove("hidden");
  $("#tabbar").classList.add("hidden");
  $("#new-session-btn").classList.add("hidden");
}
function renderAll() {
  const { report, session } = S.data, c = report.company;
  const sourceChip = session.source === "demo"
    ? `<span class="chip demo">دموی ساختگی</span>`
    : `<span class="chip mono">${esc(session.filename)}</span>`;
  $("#session-info").innerHTML = `<div class="session-meta">
      <span class="company-name">${esc(c.name)}</span>
      <span class="chip">کد ${esc(c.code)}</span>
      <span class="chip">سال ${c.fiscal_year}</span>
      <span class="chip">${esc(c.unit || "واحد نامشخص")}</span>${sourceChip}</div>`;
  $("#status-chip").innerHTML = `<span class="status-chip status-${report.status.label}">${STATUS_FA[report.status.label]}</span>`;
  const ex = report.coverage.exception_count, badge = $("#mapping-badge");
  badge.textContent = ex; badge.className = `badge${ex === 0 ? " zero" : ""}`;
  document.querySelectorAll(".tabbar .tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === S.tab));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
  $(`#tab-${S.tab}`).classList.remove("hidden");
  ({ dashboard: renderDashboard, accounts: renderAccounts, notes: renderNotes, statements: renderStatements, more: renderMore })[S.tab]();
}

/* ---------------- dashboard ---------------- */
function renderDashboard() {
  const { report } = S.data, t = report.totals, cov = report.coverage;
  const pct = cov.total_accounts ? Math.round((cov.mapped_accounts / cov.total_accounts) * 100) : 0;
  const totalCard = (label, v, hl = false) =>
    `<div class="total-card${hl ? " highlight" : ""}"><div class="label">${label}</div><div class="value${isNeg(v) ? " neg" : ""}">${fmt(v)}</div></div>`;
  const exceptions = report.exceptions.length ? `
    <div class="card" style="margin-top:14px">
      <h3 style="margin-top:0">صف استثنا (${report.exceptions.length})</h3>
      <div class="item-list">${report.exceptions.map((e) => `
        <div class="item-card">
          <div class="item-top">
            <div><div class="item-title">${esc(e.account_name)}</div><div class="item-code mono">${esc(e.account_code)} · سطر منبع ${e.source_row}</div></div>
            <span class="item-amount${isNeg(e.closing) ? " neg" : ""}">${fmt(e.closing)}</span>
          </div>
          <div class="item-sub"><span class="approval-chip approval-none">${esc(e.code)}</span> ${esc(e.details)}</div>
          <div class="item-actions"><button class="btn small primary" data-action="resolve-exception" data-code="${esc(e.account_code)}">رسیدگی و نگاشت</button></div>
        </div>`).join("")}</div>
    </div>` : `<div class="card" style="margin-top:14px"><b style="color:var(--green)">✓ هیچ استثنایی باقی نمانده است.</b></div>`;
  $("#tab-dashboard").innerHTML = `
    <div class="grid checks-grid">${report.checks.map((ch) => `
      <div class="check-card ${ch.passed ? "pass" : "fail"}">
        <div class="check-name">${esc(ch.name_fa)}</div>
        <div class="check-state">${ch.passed ? "✓ قبول" : "✗ رد"}</div>
        ${ch.amount !== null ? `<div class="check-amount">${fmt(ch.amount)}</div>` : ""}
        <div class="check-details">${esc(ch.details)}</div>
      </div>`).join("")}</div>
    <div class="card"><b>پوشش نگاشت:</b> ${cov.mapped_accounts} از ${cov.total_accounts} حساب (${pct}٪)
      <div class="coverage-bar-wrap" style="margin-top:8px"><div class="coverage-bar" style="width:${pct}%"></div></div></div>
    <div class="grid totals-grid">
      ${totalCard("جمع دارایی‌ها", t.assets)}${totalCard("جمع بدهی‌ها", t.liabilities)}
      ${totalCard("حقوق مالکانه", t.equity)}${totalCard("درآمدها", t.revenue)}
      ${totalCard("هزینه‌ها", t.expenses)}${totalCard("سود (زیان) دوره", t.profit, true)}
    </div>${exceptions}`;
}

/* ---------------- accounts ---------------- */
function mappingSummary(a) {
  if (a.conflict) return `<span class="approval-chip approval-none">تعارض نگاشت</span>`;
  if (!a.mapping) return `<span class="approval-chip approval-none">بدون نگاشت</span>`;
  const m = a.mapping;
  const note = S.data.notes.find((n) => n.statement === m.statement && n.section === m.section && n.note_number === m.note_number && n.subnote_code === m.subnote_code);
  const label = note ? `${note.note_number} — ${note.note_title}` : m.note_number;
  return `<span class="mono">${esc(m.statement)}/${esc(m.section)}</span> · ${esc(label)} <span class="approval-chip approval-${esc(m.approval_status)}">${APPROVAL_FA[m.approval_status] || m.approval_status}</span>`;
}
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
function accountCard(a) {
  return `<div class="item-card">
      <div class="item-top">
        <div><div class="item-title">${esc(a.name)}</div><div class="item-code mono">${esc(a.code)} · کل ${esc(a.general_code)} · سطر ${a.source_row}</div></div>
        <span class="item-amount${isNeg(a.closing) ? " neg" : ""}">${fmt(a.closing)}</span>
      </div>
      <div class="item-sub">${mappingSummary(a)}</div>
      <div class="item-actions">
        <button class="btn small primary" data-action="map-account" data-code="${esc(a.code)}">${a.mapping ? "ویرایش نگاشت" : "تعیین مقصد"}</button>
        <button class="btn small" data-action="edit-account" data-code="${esc(a.code)}">ویرایش حساب</button>
        <button class="btn small" data-action="rename-account" data-code="${esc(a.code)}">تغییر کد</button>
        <button class="btn small danger" data-action="delete-account" data-code="${esc(a.code)}">حذف</button>
      </div>
    </div>`;
}
function updateAccList() {
  const list = $("#acc-list"); if (!list) return;
  const rows = filteredAccounts().map(accountCard).join("");
  list.innerHTML = rows || `<div class="card muted">حسابی با این فیلتر یافت نشد.</div>`;
}
function renderAccounts() {
  $("#tab-accounts").innerHTML = `
    <div class="table-toolbar">
      <input type="search" id="acc-search" placeholder="جستجوی کد یا نام…" value="${esc(S.search)}">
      <select id="acc-filter">
        <option value="all">همه</option><option value="unmapped">بدون نگاشت</option>
        <option value="unapproved">تأییدنشده</option><option value="conflict">تعارض</option>
      </select>
      <button class="btn accent small" data-action="add-account">+ حساب جدید</button>
    </div>
    <p class="muted">${S.data.accounts.length} حساب · مانده بدهکار-مثبت · هر تغییر در ردّ ممیزی ثبت می‌شود</p>
    <div class="item-list" id="acc-list"></div>`;
  $("#acc-filter").value = S.filter;
  $("#acc-search").oninput = (e) => { S.search = e.target.value; updateAccList(); };
  $("#acc-filter").onchange = (e) => { S.filter = e.target.value; updateAccList(); };
  updateAccList();
}

/* ---------------- account forms ---------------- */
function accountFormHtml(a) {
  const v = a || { full_code: "", name: "", general_code: "", general_name: "", opening: "0", debit: "0", credit: "0", subsidiary_code: "", subsidiary_name: "", row_status: "Draft" };
  const codeField = a
    ? `<div class="form-field full"><span>کد حساب (ثابت)</span><input value="${esc(v.full_code)}" disabled></div>`
    : `<div class="form-field full"><span>کد کامل حساب *</span><input id="f-code" value="${esc(v.full_code)}" placeholder="مثلاً 1201"></div>`;
  return `<div class="form-grid">
      ${codeField}
      <div class="form-field full"><span>نام حساب *</span><input id="f-name" value="${esc(v.name)}"></div>
      <div class="form-field"><span>کد حساب کل *</span><input id="f-gencode" value="${esc(v.general_code)}"></div>
      <div class="form-field"><span>نام حساب کل *</span><input id="f-genname" value="${esc(v.general_name)}"></div>
      <div class="form-field"><span>کد معین (اختیاری)</span><input id="f-subcode" value="${esc(v.subsidiary_code)}"></div>
      <div class="form-field"><span>نام معین (اختیاری)</span><input id="f-subname" value="${esc(v.subsidiary_name)}"></div>
      <div class="form-field"><span>مانده ابتدای دوره</span><input id="f-opening" inputmode="decimal" value="${esc(v.opening)}"></div>
      <div class="form-field"><span>گردش بدهکار</span><input id="f-debit" inputmode="decimal" value="${esc(v.debit)}"></div>
      <div class="form-field"><span>گردش بستانکار</span><input id="f-credit" inputmode="decimal" value="${esc(v.credit)}"></div>
      <div class="form-field"><span>وضعیت سطر</span><select id="f-rowstatus">
        <option value="Draft">Draft</option><option value="Reviewed">Reviewed</option><option value="Approved">Approved</option>
      </select></div>
      <div class="form-field full"><span>مانده پایان دوره (محاسبه‌شده)</span><div class="computed-box">بدهکار+ = <b id="f-closing">—</b></div></div>
    </div>
    <p class="form-hint">مانده پایان دوره از «ابتدای دوره + بدهکار − بستانکار» محاسبه می‌شود؛ هیچ مبلغی حدس زده نمی‌شود.</p>
    <div class="form-actions">
      <button class="btn primary" data-action="submit-account" data-code="${a ? esc(a.code) : ""}">${a ? "ذخیره تغییرات" : "افزودن حساب"}</button>
      <button class="btn ghost" data-action="close-sheet">انصراف</button>
    </div>`;
}
function wireAccountForm(a) {
  $("#f-rowstatus").value = a?.row_status || "Draft";
  const calc = () => {
    const o = parseFloat($("#f-opening").value) || 0, d = parseFloat($("#f-debit").value) || 0, c = parseFloat($("#f-credit").value) || 0;
    $("#f-closing").textContent = fmt(String(o + d - c));
  };
  ["f-opening", "f-debit", "f-credit"].forEach((id) => $("#" + id).addEventListener("input", calc));
  calc();
}
function submitAccount(code) {
  const body = {
    sid: sid(), name: $("#f-name").value, general_code: $("#f-gencode").value, general_name: $("#f-genname").value,
    opening: $("#f-opening").value || "0", debit: $("#f-debit").value || "0", credit: $("#f-credit").value || "0",
    row_status: $("#f-rowstatus").value, subsidiary_code: $("#f-subcode").value, subsidiary_name: $("#f-subname").value,
    actor: actor(),
  };
  try {
    if (code) applyPayload(call("update_account", { ...body, code }));
    else applyPayload(call("add_account", { ...body, full_code: $("#f-code").value }));
    closeSheet(); toast(code ? "حساب ویرایش شد." : "حساب جدید افزوده شد؛ اکنون مقصدش را تعیین کنید.", "success");
  } catch (err) { toast(err.message, "error"); }
}
function openRename(a) {
  openSheet("تغییر کد حساب", `<div class="form-grid">
      <div class="form-field full"><span>کد فعلی</span><input value="${esc(a.code)}" disabled></div>
      <div class="form-field full"><span>کد جدید *</span><input id="f-newcode" placeholder="کد جدید"></div>
    </div><p class="form-hint">نگاشت این حساب به‌صورت خودکار به کد جدید منتقل می‌شود.</p>
    <div class="form-actions"><button class="btn primary" data-action="submit-rename" data-code="${esc(a.code)}">تغییر کد</button>
    <button class="btn ghost" data-action="close-sheet">انصراف</button></div>`);
}
function submitRename(code) {
  try {
    applyPayload(call("rename_account", { sid: sid(), code, new_code: $("#f-newcode").value, actor: actor() }));
    closeSheet(); toast("کد حساب تغییر کرد و نگاشت منتقل شد.", "success");
  } catch (err) { toast(err.message, "error"); }
}
function deleteAccount(code) {
  if (!confirm(`حساب ${code} و نگاشت آن حذف شود؟`)) return;
  try { applyPayload(call("delete_account", { sid: sid(), code, actor: actor() })); toast("حساب حذف شد.", "success"); }
  catch (err) { toast(err.message, "error"); }
}

/* ---------------- mapping form ---------------- */
function noteOptions(statement, section) {
  return S.data.notes.filter((n) => n.statement === statement && n.section === section);
}
function openMapping(a) {
  const m = a.mapping || {};
  const statements = [...S.meta.rendered_statements, ...S.meta.deferred_statements];
  openSheet(`نگاشت حساب ${a.code}`, `<div class="form-grid">
      <div class="form-field full"><span>حساب</span><input value="${esc(a.code)} — ${esc(a.name)}" disabled></div>
      <div class="form-field"><span>صورت مالی</span><select id="m-statement">${statements.map((st) => `<option value="${st}">${esc(S.meta.statement_labels_fa[st])} (${st})</option>`).join("")}</select></div>
      <div class="form-field"><span>بخش</span><select id="m-section"></select></div>
      <div class="form-field full"><span>یادداشت / زیریادداشت</span><select id="m-note"></select></div>
      <div class="form-field"><span>وضعیت تأیید</span><select id="m-approval">
        <option value="Draft">Draft</option><option value="Reviewed">Reviewed</option><option value="Approved">Approved</option>
      </select></div>
      <div class="form-field"><span>نام بازبین</span><input id="m-reviewer" value="${esc(m.reviewer || actor())}" placeholder="برای Reviewed/Approved الزامی"></div>
    </div>
    <div class="form-actions">
      <button class="btn primary" data-action="submit-mapping" data-code="${esc(a.code)}">ثبت نگاشت</button>
      ${a.mapping ? `<button class="btn danger" data-action="clear-mapping" data-code="${esc(a.code)}">حذف نگاشت</button>` : ""}
      <button class="btn ghost" data-action="close-sheet">انصراف</button>
    </div>`, () => {
    const stSel = $("#m-statement"), secSel = $("#m-section"), noteSel = $("#m-note");
    stSel.value = m.statement || "BS";
    const fillSections = () => {
      const st = stSel.value;
      const sections = S.meta.section_policy[st] ? Object.keys(S.meta.section_policy[st])
        : [...new Set(S.data.notes.filter((n) => n.statement === st).map((n) => n.section))];
      secSel.innerHTML = sections.map((sec) => `<option value="${esc(sec)}">${esc(S.meta.section_labels_fa[sec] || sec)}</option>`).join("");
      if (m.section && sections.includes(m.section)) secSel.value = m.section;
      fillNotes();
    };
    const fillNotes = () => {
      const opts = noteOptions(stSel.value, secSel.value);
      noteSel.innerHTML = opts.length ? opts.map((n) => {
        const val = `${n.note_number}|${n.subnote_code}`;
        const label = `${n.note_number} — ${n.note_title}${n.subnote_code ? ` / ${n.subnote_code} ${n.subnote_title}` : ""}`;
        return `<option value="${esc(val)}">${esc(label)}</option>`;
      }).join("") : `<option value="">— یادداشتی تعریف نشده؛ ابتدا از زبانهٔ یادداشت‌ها اضافه کنید —</option>`;
      const cur = `${m.note_number}|${m.subnote_code || ""}`;
      if ([...noteSel.options].some((o) => o.value === cur)) noteSel.value = cur;
    };
    stSel.onchange = fillSections; secSel.onchange = fillNotes; fillSections();
    $("#m-approval").value = m.approval_status || "Draft";
  });
}
function submitMapping(code) {
  const noteVal = $("#m-note").value;
  if (!noteVal) { toast("برای این بخش یادداشتی نیست؛ ابتدا یادداشت اضافه کنید.", "error"); return; }
  const [note_number, subnote_code] = noteVal.split("|");
  const approval_status = $("#m-approval").value, reviewer = $("#m-reviewer").value.trim();
  if (approval_status !== "Draft" && !reviewer) { toast("برای Reviewed/Approved نام بازبین الزامی است.", "error"); return; }
  try {
    applyPayload(call("set_mapping", { sid: sid(), code, statement: $("#m-statement").value, section: $("#m-section").value, note_number, subnote_code: subnote_code || "", approval_status, reviewer, actor: actor() }));
    closeSheet(); toast(`نگاشت حساب ${code} ثبت شد.`, "success");
  } catch (err) { toast(err.message, "error"); }
}
function clearMapping(code) {
  try { applyPayload(call("clear_mapping", { sid: sid(), code, actor: actor() })); closeSheet(); toast("نگاشت حذف شد.", "success"); }
  catch (err) { toast(err.message, "error"); }
}

/* ---------------- notes ---------------- */
function updateNoteList() {
  const list = $("#note-list"); if (!list) return;
  const q = S.noteSearch.trim();
  const notes = S.data.notes.filter((n) => !q || n.note_number.includes(q) || n.note_title.includes(q) || n.section.includes(q));
  const groups = {};
  for (const n of notes) { const k = `${n.statement}|${n.section}`; (groups[k] = groups[k] || []).push(n); }
  const usedKeys = new Set(S.data.accounts.filter((a) => a.mapping).map((a) => `${a.mapping.statement}|${a.mapping.section}|${a.mapping.note_number}|${a.mapping.subnote_code}`));
  let html = "";
  const order = Object.keys(groups).sort();
  if (!order.length) html = `<div class="card muted">یادداشتی یافت نشد.</div>`;
  for (const k of order) {
    const [st, sec] = k.split("|");
    html += `<div class="section-label">${esc(S.meta.statement_labels_fa[st] || st)} / ${esc(S.meta.section_labels_fa[sec] || sec)}</div><div class="item-list">`;
    for (const n of groups[k].sort((a, b) => a.note_number.localeCompare(b.note_number) || a.subnote_code.localeCompare(b.subnote_code))) {
      const key = `${n.statement}|${n.section}|${n.note_number}|${n.subnote_code}`;
      const inUse = usedKeys.has(key);
      html += `<div class="item-card">
        <div class="item-top">
          <div><div class="item-title">${esc(n.note_title)}${n.subnote_code ? ` <span class="muted">/ ${esc(n.subnote_code)} ${esc(n.subnote_title)}</span>` : ""}</div>
          <div class="item-code mono">یادداشت ${esc(n.note_number)}${n.subnote_code ? ` · زیریادداشت ${esc(n.subnote_code)}` : ""}</div></div>
          ${inUse ? `<span class="approval-chip approval-Approved">در استفاده</span>` : `<span class="approval-chip">آزاد</span>`}
        </div>
        <div class="item-actions">
          <button class="btn small" data-action="edit-note" data-key="${esc(key)}">ویرایش عنوان</button>
          <button class="btn small danger" data-action="delete-note" data-key="${esc(key)}" ${inUse ? 'title="ابتدا نگاشت‌های متصل را جابه‌جا کنید"' : ""}>حذف</button>
        </div>
      </div>`;
    }
    html += `</div>`;
  }
  list.innerHTML = html;
}
function renderNotes() {
  $("#tab-notes").innerHTML = `<div class="table-toolbar">
      <input type="search" id="note-search" placeholder="جستجوی یادداشت…" value="${esc(S.noteSearch)}">
      <button class="btn accent small" data-action="add-note">+ یادداشت جدید</button>
    </div><p class="muted">${S.data.notes.length} یادداشت/زیریادداشت · مقصدهای نگاشت از اینجا تعریف می‌شوند</p>
    <div id="note-list"></div>`;
  $("#note-search").oninput = (e) => { S.noteSearch = e.target.value; updateNoteList(); };
  updateNoteList();
}
function noteFormHtml(n) {
  const statements = [...S.meta.rendered_statements, ...S.meta.deferred_statements];
  const v = n || { statement: "BS", section: "Assets", note_number: "", note_title: "", subnote_code: "", subnote_title: "" };
  const keyLocked = !!n;
  return `<div class="form-grid">
      <div class="form-field"><span>صورت مالی</span><select id="n-statement" ${keyLocked ? "disabled" : ""}>${statements.map((st) => `<option value="${st}">${esc(S.meta.statement_labels_fa[st])} (${st})</option>`).join("")}</select></div>
      <div class="form-field"><span>بخش *</span><input id="n-section" value="${esc(v.section)}" ${keyLocked ? "disabled" : ""} placeholder="Assets / Liabilities / …"></div>
      <div class="form-field"><span>شماره یادداشت *</span><input id="n-number" value="${esc(v.note_number)}" ${keyLocked ? "disabled" : ""}></div>
      <div class="form-field"><span>کد زیریادداشت (اختیاری)</span><input id="n-subcode" value="${esc(v.subnote_code)}" ${keyLocked ? "disabled" : ""}></div>
      <div class="form-field full"><span>عنوان یادداشت *</span><input id="n-title" value="${esc(v.note_title)}"></div>
      <div class="form-field full"><span>عنوان زیریادداشت</span><input id="n-subtitle" value="${esc(v.subnote_title)}"></div>
    </div>
    ${keyLocked ? `<p class="form-hint">کلید یادداشت ثابت است؛ فقط عنوان‌ها ویرایش می‌شوند.</p>` : `<p class="form-hint">برای زیریادداشت، کد و عنوان آن را پر کنید. بخش‌های استاندارد: Assets، Liabilities، Equity، Revenue، Expenses.</p>`}
    <div class="form-actions">
      <button class="btn primary" data-action="submit-note" data-key="${n ? esc(`${n.statement}|${n.section}|${n.note_number}|${n.subnote_code}`) : ""}">${n ? "ذخیره عنوان" : "افزودن یادداشت"}</button>
      <button class="btn ghost" data-action="close-sheet">انصراف</button>
    </div>`;
}
function submitNote(key) {
  const body = {
    sid: sid(), statement: $("#n-statement").value, section: $("#n-section").value,
    note_number: $("#n-number").value, note_title: $("#n-title").value,
    subnote_code: $("#n-subcode").value, subnote_title: $("#n-subtitle").value, actor: actor(),
  };
  try {
    if (key) { const [st, sec, num, sub] = key.split("|"); Object.assign(body, { statement: st, section: sec, note_number: num, subnote_code: sub }); }
    applyPayload(call(key ? "update_note" : "add_note", body));
    closeSheet(); toast(key ? "عنوان یادداشت ویرایش شد." : "یادداشت جدید افزوده شد.", "success");
  } catch (err) { toast(err.message, "error"); }
}
function deleteNote(key) {
  const [statement, section, note_number, subnote_code] = key.split("|");
  if (!confirm("این یادداشت حذف شود؟")) return;
  try {
    applyPayload(call("delete_note", { sid: sid(), statement, section, note_number, subnote_code, actor: actor() }));
    toast("یادداشت حذف شد.", "success");
  } catch (err) { toast(err.message, "error"); }
}

/* ---------------- statements ---------------- */
function renderStatements() {
  const code = S.statementView;
  const { report } = S.data, st = report.statements[code], c = report.company;
  const sections = st.sections.map((sec) => `
    <div class="statement-section">
      <div class="section-head"><span>${esc(sec.label_fa)}</span><span class="note-total${isNeg(sec.total) ? " neg" : ""}">${fmt(sec.total)}</span></div>
      ${sec.lines.map((line) => {
        const key = `${code}|${sec.name}|${line.note_number}|${line.subnote_code}`;
        const open = S.expanded.has(key);
        const title = `${line.note_title}${line.subnote_code ? ` / ${line.subnote_code} ${line.subnote_title}` : ""}`;
        return `<div class="note-line" data-action="toggle-line" data-key="${esc(key)}">
            <span class="note-title"><span class="note-number">${esc(line.note_number)}</span>${esc(title)} <span class="muted">${open ? "▾" : "◂"} ${line.accounts.length} حساب</span></span>
            <span class="note-total${isNeg(line.total) ? " neg" : ""}">${fmt(line.total)}</span></div>
          ${open ? `<div class="drill"><div class="table-wrap"><table>
            <thead><tr><th>کد</th><th>حساب</th><th class="num">مانده دفتر</th><th class="num">نمایشی</th><th>سطر</th><th>تأیید</th></tr></thead>
            <tbody>${line.accounts.map((a) => `<tr><td class="mono">${esc(a.code)}</td><td>${esc(a.name)}</td>${numCell(a.closing)}${numCell(a.display)}<td class="num">${a.source_row}</td><td><span class="approval-chip approval-${esc(a.approval_status)}">${APPROVAL_FA[a.approval_status] || a.approval_status}</span></td></tr>`).join("")}</tbody>
          </table></div></div>` : ""}`;
      }).join("") || `<div class="note-line muted">رقمی در این بخش منظور نشده است.</div>`}
    </div>`).join("");
  const grand = code === "BS"
    ? `<div class="statement-total"><span>جمع دارایی‌ها</span><span class="note-total">${fmt(report.totals.assets)}</span></div>
       <div class="statement-total"><span>جمع بدهی‌ها و حقوق مالکانه</span><span class="note-total">${fmt(report.totals.liabilities_and_equity)}</span></div>`
    : `<div class="statement-total"><span>سود (زیان) دوره</span><span class="note-total${isNeg(report.totals.profit) ? " neg" : ""}">${fmt(report.totals.profit)}</span></div>`;
  $("#tab-statements").innerHTML = `
    <div class="statement-tools">
      <div class="segmented">
        <button data-action="view-statement" data-code="BS" class="${code === "BS" ? "active" : ""}">ترازنامه</button>
        <button data-action="view-statement" data-code="IS" class="${code === "IS" ? "active" : ""}">سود و زیان</button>
      </div>
      <button class="btn small ghost" data-action="print">🖨 چاپ</button>
    </div>
    <div class="statement-paper">
      <div class="statement-head"><h2>${esc(st.label_fa)}</h2>
        <div class="sub">${esc(c.name)} — سال مالی ${c.fiscal_year} — به ${esc(c.unit || "واحد نامشخص")}</div>
        <span class="draft-watermark">${STATUS_FA[report.status.label]} · پیش‌نویس کاری، نه صورت مالی رسمی</span></div>
      ${sections}${grand}
      ${code === "BS" ? `<p class="muted">سود دوره (${fmt(report.totals.profit)}) از طریق معادلهٔ حسابداری در حقوق مالکانه کنترل می‌شود.</p>` : ""}
    </div>`;
}

/* ---------------- more / audit / export ---------------- */
function renderMore() {
  const { report, session, audit_trail: trail } = S.data, c = report.company;
  const prov = (k, v, mono = false) => `<div class="prov-item"><div class="k">${k}</div><div class="v${mono ? " mono" : ""}">${esc(v)}</div></div>`;
  $("#tab-more").innerHTML = `
    <div class="card" style="margin-bottom:14px">
      <h3 style="margin-top:0">شرکت و سال مالی</h3>
      <div class="provenance-grid">
        ${prov("نام", c.name)}${prov("کد", c.code, true)}${prov("سال مالی", c.fiscal_year)}
        ${prov("واحد", c.unit || "—")}${prov("ارز", c.currency || "—")}
      </div>
      <button class="btn block" data-action="edit-company">ویرایش اطلاعات شرکت</button>
    </div>
    <div class="card" style="margin-bottom:14px">
      <h3 style="margin-top:0">خروجی و ذخیره</h3>
      <div class="action-stack">
        <button class="btn primary block" data-action="export-report">⬇ دانلود گزارش اکسل (صورت‌ها + کنترل‌ها + ردّ ممیزی)</button>
        <button class="btn accent block" data-action="export-workspace">💾 ذخیرهٔ کارگاه (قابل آپلود مجدد برای ادامهٔ کار)</button>
        <button class="btn danger block" data-action="delete-session">حذف جلسه از حافظه</button>
      </div>
      <p class="muted">جلسه‌ها فقط در حافظهٔ مرورگر هستند؛ «ذخیرهٔ کارگاه» را دانلود کنید و بعداً دوباره آپلود کنید تا کار ادامه یابد.</p>
    </div>
    <div class="card" style="margin-bottom:14px">
      <h3 style="margin-top:0">شناسنامه</h3>
      <div class="provenance-grid">
        ${prov("SHA-256 فایل ورودی", report.source_sha256, true)}
        ${prov("زمان ایجاد (UTC)", session.created_at, true)}
        ${prov("منبع", session.source === "demo" ? "دموی ساختگی" : `فایل ${session.filename}`)}
        ${prov("نسخهٔ موتور", report.engine_version, true)}
      </div>
    </div>
    <div class="card">
      <h3 style="margin-top:0">ردّ ممیزی (${trail.length})</h3>
      ${trail.length ? `<div class="table-wrap"><table>
        <thead><tr><th>زمان</th><th>کاربر</th><th>حساب</th><th>اقدام</th><th>قبل</th><th>بعد</th></tr></thead>
        <tbody>${trail.map((e) => `<tr><td class="mono">${esc(e.at)}</td><td>${esc(e.actor)}</td><td class="mono">${esc(e.account_code)}</td><td>${esc(e.action)}</td><td class="mono">${esc(e.before)}</td><td class="mono">${esc(e.after)}</td></tr>`).join("")}</tbody>
      </table></div>` : `<p class="muted">هنوز تغییری ثبت نشده است.</p>`}
    </div>`;
}
function openCompany() {
  const c = S.data.report.company;
  openSheet("ویرایش شرکت", `<div class="form-grid">
      <div class="form-field full"><span>نام شرکت *</span><input id="c-name" value="${esc(c.name)}"></div>
      <div class="form-field"><span>کد شرکت *</span><input id="c-code" value="${esc(c.code)}"></div>
      <div class="form-field"><span>سال مالی *</span><input id="c-year" inputmode="numeric" value="${c.fiscal_year}"></div>
      <div class="form-field"><span>واحد پول</span><input id="c-unit" value="${esc(c.unit)}"></div>
      <div class="form-field"><span>ارز</span><input id="c-currency" value="${esc(c.currency)}"></div>
      <div class="form-field full"><span>تهیه‌کننده</span><input id="c-prepared" value="${esc(c.prepared_by)}"></div>
    </div>
    <div class="form-actions"><button class="btn primary" data-action="submit-company">ذخیره</button>
    <button class="btn ghost" data-action="close-sheet">انصراف</button></div>`);
}
function submitCompany() {
  try {
    applyPayload(call("update_company", { sid: sid(), name: $("#c-name").value, code: $("#c-code").value, fiscal_year: parseInt($("#c-year").value, 10), unit: $("#c-unit").value, currency: $("#c-currency").value, prepared_by: $("#c-prepared").value, actor: actor() }));
    closeSheet(); toast("اطلاعات شرکت ویرایش شد.", "success");
  } catch (err) { toast(err.message, "error"); }
}
function exportReport() {
  try { const r = call("export_report", { sid: sid() }); downloadB64(r.bytes_b64, r.filename); toast("گزارش اکسل دانلود شد.", "success"); }
  catch (err) { toast(err.message, "error"); }
}
function exportWorkspace() {
  try { const r = call("export_workspace", { sid: sid() }); downloadB64(r.bytes_b64, r.filename); toast("ذخیرهٔ کارگاه دانلود شد.", "success"); }
  catch (err) { toast(err.message, "error"); }
}
function deleteSession() {
  if (!confirm("جلسه از حافظهٔ مرورگر حذف شود؟ فایل‌های دانلودشده باقی می‌مانند.")) return;
  try { call("delete_session", { sid: sid() }); leaveWorkspace(); toast("جلسه حذف شد.", "success"); }
  catch (err) { toast(err.message, "error"); }
}

/* ---------------- bottom sheet ---------------- */
function openSheet(title, html, onMount) {
  $("#sheet-title").textContent = title;
  $("#sheet-body").innerHTML = html;
  $("#sheet").classList.remove("hidden");
  $("#sheet-backdrop").classList.remove("hidden");
  document.body.style.overflow = "hidden";
  if (onMount) onMount();
}
function closeSheet() {
  $("#sheet").classList.add("hidden");
  $("#sheet-backdrop").classList.add("hidden");
  document.body.style.overflow = "";
}

/* ---------------- events ---------------- */
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-action]");
  if (!el) return;
  const { action, code, key } = el.dataset;
  const findAcc = (c) => S.data.accounts.find((a) => a.code === c);
  if (action === "close-sheet") closeSheet();
  else if (action === "add-account") openSheet("افزودن حساب جدید", accountFormHtml(null), () => wireAccountForm(null));
  else if (action === "edit-account") { const a = findAcc(code); openSheet(`ویرایش حساب ${code}`, accountFormHtml(a), () => wireAccountForm(a)); }
  else if (action === "submit-account") submitAccount(code);
  else if (action === "rename-account") openRename(findAcc(code));
  else if (action === "submit-rename") submitRename(code);
  else if (action === "delete-account") deleteAccount(code);
  else if (action === "map-account") openMapping(findAcc(code));
  else if (action === "submit-mapping") submitMapping(code);
  else if (action === "clear-mapping") clearMapping(code);
  else if (action === "resolve-exception") { S.tab = "accounts"; renderAll(); openMapping(findAcc(code)); }
  else if (action === "add-note") openSheet("افزودن یادداشت جدید", noteFormHtml(null), () => { $("#n-statement").value = "BS"; });
  else if (action === "edit-note") { const n = S.data.notes.find((x) => `${x.statement}|${x.section}|${x.note_number}|${x.subnote_code}` === key); openSheet("ویرایش یادداشت", noteFormHtml(n), () => { $("#n-statement").value = n.statement; }); }
  else if (action === "submit-note") submitNote(key);
  else if (action === "delete-note") deleteNote(key);
  else if (action === "view-statement") { S.statementView = code; renderStatements(); }
  else if (action === "toggle-line") { S.expanded.has(key) ? S.expanded.delete(key) : S.expanded.add(key); renderStatements(); }
  else if (action === "print") window.print();
  else if (action === "edit-company") openCompany();
  else if (action === "submit-company") submitCompany();
  else if (action === "export-report") exportReport();
  else if (action === "export-workspace") exportWorkspace();
  else if (action === "delete-session") deleteSession();
});

document.addEventListener("DOMContentLoaded", () => {
  $("#actor-input").value = localStorage.getItem("aram-actor") || "";
  $("#actor-input").addEventListener("input", (e) => localStorage.setItem("aram-actor", e.target.value));
  $("#upload-btn").addEventListener("click", () => $("#file-input").click());
  $("#file-input").addEventListener("change", (e) => { if (e.target.files[0]) uploadFile(e.target.files[0]); });
  $("#demo-btn").addEventListener("click", startDemo);
  $("#new-session-btn").addEventListener("click", leaveWorkspace);
  $("#sheet-close").addEventListener("click", closeSheet);
  $("#sheet-backdrop").addEventListener("click", closeSheet);
  $("#tabbar").addEventListener("click", (e) => {
    const tab = e.target.closest(".tab");
    if (!tab || !S.data) return;
    S.tab = tab.dataset.tab; renderAll(); window.scrollTo({ top: 0 });
  });
  boot();
});
