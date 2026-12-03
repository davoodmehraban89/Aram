"""JSON-in / JSON-out bridge that runs the exact Aram engine in the browser.

This mirrors backend/src/aram_backend/pilot_api.py but without FastAPI, so the
identical, tested engine/store/editing code runs client-side under Pyodide.
Everything stays in memory; the durable artifacts are the exported workbooks.
"""

from __future__ import annotations

import base64
import json
import re

from aram_backend.pilot_demo import build_demo_workbook
from aram_backend.pilot_editing import (
    DuplicateAccountError,
    DuplicateNoteError,
    EditingError,
    NoteInUseError,
    UnknownNoteError,
    make_company,
    make_note,
)
from aram_backend.pilot_engine import (
    DEFERRED_STATEMENTS,
    RENDERED_STATEMENTS,
    SECTION_LABELS_FA,
    SECTION_POLICY,
    STATEMENT_LABELS_FA,
    PilotModelError,
    accounts_table,
    build_report,
    export_report_workbook,
    export_working_workbook,
    notes_table,
    parse_pilot_model,
)
from aram_backend.pilot_store import (
    InvalidApprovalError,
    PilotSessionStore,
    UnknownAccountError,
    UnknownSessionError,
    UnknownTargetError,
)

store = PilotSessionStore()


def _payload(session_id: str) -> dict:
    session, working, trail = store.snapshot(session_id)
    report = build_report(working, working.mappings)
    return {
        "session": {
            "id": session.id, "created_at": session.created_at,
            "source": session.source, "filename": session.filename,
        },
        "report": report,
        "accounts": accounts_table(working, working.mappings),
        "notes": notes_table(working),
        "audit_trail": trail,
    }


def _meta() -> dict:
    return {
        "rendered_statements": list(RENDERED_STATEMENTS),
        "deferred_statements": list(DEFERRED_STATEMENTS),
        "statement_labels_fa": STATEMENT_LABELS_FA,
        "section_policy": SECTION_POLICY,
        "section_labels_fa": SECTION_LABELS_FA,
        "contract": "Pilot workbook v0.1",
        "disclaimer_fa": "خروجی این ابزار پیش‌نویس کاری برای بررسی است، نه صورت مالی رسمی.",
    }


def _create(data: bytes, source: str, filename: str) -> dict:
    model = parse_pilot_model(data)
    session = store.create(model, source=source, filename=filename)
    return _payload(session.id)


def _export(session_id: str, kind: str) -> dict:
    session = store.get(session_id)
    _, working, trail = store.snapshot(session_id)
    safe = re.sub(r"[^A-Za-z0-9_-]", "", working.company.code) or "session"
    if kind == "workspace":
        data = export_working_workbook(working)
        name = f"aram-workspace-{safe}-{working.company.fiscal_year}.xlsx"
    else:
        report = build_report(working, working.mappings)
        data = export_report_workbook(working, working.mappings, report, trail, session.source)
        name = f"aram-pilot-{safe}-{working.company.fiscal_year}.xlsx"
    return {"filename": name, "bytes_b64": base64.b64encode(data).decode("ascii")}


def _dispatch(action: str, d: dict):
    if action == "meta":
        return _meta()
    if action == "demo":
        return _create(build_demo_workbook(), "demo", "aram-synthetic-demo.xlsx")
    if action == "upload":
        raw = base64.b64decode(d["bytes_b64"])
        if not raw:
            raise EditingError("فایل خالی است.")
        return _create(raw, "upload", d.get("filename", "upload.xlsx"))
    if action == "get":
        return _payload(d["sid"])
    if action == "delete_session":
        store.delete(d["sid"])
        return {"deleted": d["sid"]}
    if action == "set_mapping":
        store.set_mapping(
            d["sid"], d["code"], statement=d["statement"].strip(), section=d["section"].strip(),
            note_number=d["note_number"].strip(), subnote_code=d.get("subnote_code", "").strip(),
            approval_status=d.get("approval_status", "Draft"), reviewer=d.get("reviewer", ""),
            actor=d.get("actor", ""),
        )
        return _payload(d["sid"])
    if action == "clear_mapping":
        store.clear_mapping(d["sid"], d["code"], actor=d.get("actor", ""))
        return _payload(d["sid"])
    if action == "add_account":
        store.add_account(
            d["sid"], full_code=d["full_code"], name=d["name"], general_code=d["general_code"],
            general_name=d["general_name"], opening=d.get("opening", "0"), debit=d.get("debit", "0"),
            credit=d.get("credit", "0"), source_row=d.get("source_row"), row_status=d.get("row_status", "Draft"),
            subsidiary_code=d.get("subsidiary_code", ""), subsidiary_name=d.get("subsidiary_name", ""),
            actor=d.get("actor", ""),
        )
        return _payload(d["sid"])
    if action == "update_account":
        store.update_account(
            d["sid"], d["code"], name=d["name"], general_code=d["general_code"],
            general_name=d["general_name"], opening=d.get("opening", "0"), debit=d.get("debit", "0"),
            credit=d.get("credit", "0"), row_status=d.get("row_status", "Draft"),
            subsidiary_code=d.get("subsidiary_code", ""), subsidiary_name=d.get("subsidiary_name", ""),
            actor=d.get("actor", ""),
        )
        return _payload(d["sid"])
    if action == "rename_account":
        store.rename_account(d["sid"], d["code"], d["new_code"], actor=d.get("actor", ""))
        return _payload(d["sid"])
    if action == "delete_account":
        store.delete_account(d["sid"], d["code"], actor=d.get("actor", ""))
        return _payload(d["sid"])
    if action == "add_note":
        note = make_note(
            statement=d["statement"], section=d["section"], note_number=d["note_number"],
            note_title=d["note_title"], subnote_code=d.get("subnote_code", ""),
            subnote_title=d.get("subnote_title", ""),
        )
        store.add_note(d["sid"], note, actor=d.get("actor", ""))
        return _payload(d["sid"])
    if action == "update_note":
        key = (d["statement"].strip(), d["section"].strip(), d["note_number"].strip(), d.get("subnote_code", "").strip())
        note = make_note(
            statement=d["statement"], section=d["section"], note_number=d["note_number"],
            note_title=d["note_title"], subnote_code=d.get("subnote_code", ""),
            subnote_title=d.get("subnote_title", ""),
        )
        store.update_note(d["sid"], key, note, actor=d.get("actor", ""))
        return _payload(d["sid"])
    if action == "delete_note":
        key = (d["statement"].strip(), d["section"].strip(), d["note_number"].strip(), d.get("subnote_code", "").strip())
        store.delete_note(d["sid"], key, actor=d.get("actor", ""))
        return _payload(d["sid"])
    if action == "update_company":
        company = make_company(
            code=d["code"], name=d["name"], fiscal_year=d["fiscal_year"],
            currency=d.get("currency", ""), unit=d.get("unit", ""),
            prepared_by=d.get("prepared_by", ""), status=d.get("status", "Draft"),
        )
        store.update_company(d["sid"], company, actor=d.get("actor", ""))
        return _payload(d["sid"])
    if action == "export_report":
        return _export(d["sid"], "report")
    if action == "export_workspace":
        return _export(d["sid"], "workspace")
    raise EditingError(f"اقدام ناشناخته: {action}")


def handle(action: str, data_json: str = "") -> str:
    """Single entry point called from JavaScript. Always returns a JSON string."""
    try:
        data = json.loads(data_json) if data_json else {}
    except json.JSONDecodeError:
        data = {}
    try:
        return json.dumps({"ok": True, "data": _dispatch(action, data)}, ensure_ascii=False)
    except PilotModelError as exc:
        return json.dumps({
            "ok": False,
            "error": "فایل با قرارداد پایلوت v0.1 سازگار نیست؛ خطاهای زیر را رفع کنید.",
            "issues": [
                {"severity": i.severity, "code": i.code, "sheet": i.sheet,
                 "row": i.row, "field": i.field, "message": i.message}
                for i in exc.issues
            ],
        }, ensure_ascii=False)
    except (UnknownSessionError, UnknownAccountError, UnknownNoteError) as exc:
        return json.dumps({"ok": False, "error": str(exc) or "مورد یافت نشد.", "status": 404}, ensure_ascii=False)
    except (DuplicateAccountError, DuplicateNoteError, NoteInUseError) as exc:
        return json.dumps({"ok": False, "error": str(exc), "status": 409}, ensure_ascii=False)
    except (EditingError, UnknownTargetError, InvalidApprovalError) as exc:
        return json.dumps({"ok": False, "error": str(exc), "status": 422}, ensure_ascii=False)
    except Exception as exc:  # noqa: BLE001 - surface a safe message to the UI
        return json.dumps({"ok": False, "error": f"خطای غیرمنتظره: {exc}"}, ensure_ascii=False)
