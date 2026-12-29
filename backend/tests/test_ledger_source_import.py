import hashlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from threading import Barrier
from uuid import uuid4
from zipfile import ZipFile

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from aram_backend.ingestion import register_source_document
from aram_backend.models import (
    AuditEntry,
    Company,
    FiscalYear,
    FiscalYearStatus,
    LedgerBalance,
    LedgerSourcePreview,
    LedgerSourceReceipt,
    LedgerSourceVersion,
    MappingSourceEntry,
    MappingSourceVersion,
    SourceDocument,
    User,
)
from aram_backend.services.audit import verify_chain
from aram_backend.services.ledger_source_import import (
    LedgerSourceConflict,
    LedgerSourceError,
    confirm_source_ledger,
    list_ledger_source_rows,
    preview_source_ledger,
    source_row_to_ledger_record,
)
from aram_backend.services.mapping_source import (
    MappingSourceError,
    confirm_mapping_source,
    preview_mapping_source,
)
from aram_backend.services.source_store import SourceStore
from aram_backend.services.users import create_user
from aram_backend.source_1404_rows import SOURCE_HEADERS, iter_source_rows


def mapping_source_book() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(
        (
            "کد حساب", "T1_CODE", "جاری / سرمایه ای", "T4_CODE", "T4_NAME",
            "نوع", "کد یادداشت", "شرح یادداشت", "شرح یادداشت فرعی",
            "فرمول جاری عمرانی", "فرمول یادداشت اصلی", "فرمول یادداشت فرعی",
        )
    )
    sheet.append(
        (
            "008161", "01", "جاری", "004", "تفصیل چهار", "O", "12",
            "عنوان یادداشت", "شرح فرعی", "1101O", "1101O6", "1101O6A",
        )
    )
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def source_book(*rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Source"
    sheet.append([None] * 19 + ["=SUM(T3:T4)"])
    sheet.append(SOURCE_HEADERS)
    for row in rows:
        sheet.append(row)
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def source_book_with_z_formula(*rows):
    content = source_book(*rows)
    out = BytesIO()
    with ZipFile(BytesIO(content)) as old, ZipFile(out, "w") as new:
        for name in old.namelist():
            value = old.read(name)
            if name == "xl/worksheets/sheet1.xml":
                original = b'<c r="Z3" t="inlineStr"><is><t>9007199254740990</t></is></c>'
                assert original in value
                value = value.replace(
                    original,
                    b'<c r="Z3" t="n"><f>SUM(T3:T4)</f><v>9007199254740990</v></c>',
                )
            new.writestr(name, value)
    return out.getvalue()


def source_row(*, year=1404, account="008161", debit="9007199254740993"):
    return (
        "10", "عنوان یادداشت", "شرح فرعی", "جاری", account, "o", year, "07",
        "کل آزمایشی", "001", "حساب آزمایشی", "01", "تفصیل اول", "002",
        "تفصیل دوم", "03", "تفصیل سوم", "004", "تفصیل چهارم", "0", debit,
        "3", "9007199254740990", "9007199254740990", "طبقه", "9007199254740990",
    )


def test_source_row_conversion_preserves_four_details_exact_amounts_and_all_26_columns():
    [row] = list(iter_source_rows(source_book(source_row()), current_year=1404))
    record = source_row_to_ledger_record(row)
    assert record.row_number == 3
    assert record.source_year == 1404
    assert record.account_code == "008161"
    assert record.general_code == "07"
    assert record.account_name == "حساب آزمایشی"
    assert (record.t1_code, record.t2_code, record.t3_code, record.t4_code) == (
        "01", "002", "03", "004"
    )
    assert record.cap_class == "جاری"
    assert record.opening == Decimal(0)
    assert record.debit == Decimal("9007199254740993")
    assert record.credit == Decimal(3)
    assert record.period_turnover == Decimal("9007199254740990")
    assert record.closing == Decimal("9007199254740990")
    assert record.statement_balance == Decimal("9007199254740990")
    assert len(record.source_columns) == 26
    assert record.source_columns[1] == "عنوان یادداشت"
    assert record.source_columns[12] == "تفصیل اول"
    assert record.source_columns[24] == "طبقه"
    assert record.t5_code == ""


def test_source_row_conversion_preserves_optional_formula_and_untrusted_cache():
    [row] = list(
        iter_source_rows(
            source_book_with_z_formula(source_row()),
            current_year=1404,
        )
    )
    record = source_row_to_ledger_record(row)
    assert row.issues == ()
    assert record.statement_balance is None
    assert record.source_formulas == (
        ("Z", "SUM(T3:T4)", "9007199254740990", None, None, None),
    )


def test_source_row_conversion_retains_unlabelled_extension_metadata():
    [row] = list(
        iter_source_rows(
            source_book(source_row() + ("unlabelled AA value",)),
            current_year=1404,
        )
    )
    record = source_row_to_ledger_record(row)
    assert record.source_extensions == (("AA", "unlabelled AA value", None),)
    assert len(record.source_columns) == 26


@pytest.mark.parametrize(
    "row_factory",
    [
        lambda: source_row(year=1403),
        lambda: source_row(account=""),
    ],
)
def test_source_row_conversion_refuses_comparative_or_invalid_rows(row_factory):
    [row] = list(iter_source_rows(source_book(row_factory()), current_year=1404))
    with pytest.raises(LedgerSourceError):
        source_row_to_ledger_record(row)

def _seed_mapping(session, year, user, *, account_code="008161", t1_code="01", t4_code="004"):
    document = register_source_document(
        session,
        year_id=year.id,
        filename="mapping_1404.xlsx",
        document_type="mapping",
        content=b"synthetic mapping bytes",
    )
    version = MappingSourceVersion(
        year_id=year.id,
        source_document_id=document.id,
        file_hash="a" * 64,
        filename="mapping_1404.xlsx",
        version=1,
        row_count=1,
        column_count=12,
        request_key="mapping-seed",
        preview_id="00000000-0000-4000-8000-000000000010",
        created_by=user.username,
    )
    session.add(version)
    session.flush()
    session.add(
        MappingSourceEntry(
            year_id=year.id,
            mapping_version_id=version.id,
            source_row=2,
            account_code=account_code,
            entry_type="O",
            cap_class="جاری",
            t1_code=t1_code,
            t4_code=t4_code,
            note_number="12",
            note_title="عنوان یادداشت",
            subnote_title="شرح فرعی",
            raw_values_json=[],
            formula_keys_json=[],
        )
    )
    session.flush()
    return version


def test_numeric_xml_codes_match_and_persist_without_losing_raw_spelling(session, tmp_path):
    company = Company(code="NUMERIC-SOURCE", name="Synthetic numeric source")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(session, username="numeric-source", password="synthetic-password")
    mapping = _seed_mapping(session, year, user, account_code="8161", t1_code="1", t4_code="4")
    values = list(source_row(account=8161))
    values[11] = 1
    values[17] = 4
    out = BytesIO()
    with ZipFile(BytesIO(source_book(tuple(values)))) as old, ZipFile(out, "w") as new:
        for name in old.namelist():
            value = old.read(name)
            if name == "xl/worksheets/sheet1.xml":
                for original, replacement in (
                    (b'<c r="E3" t="n"><v>8161</v>', b'<c r="E3" t="n"><v>8161.0</v>'),
                    (b'<c r="L3" t="n"><v>1</v>', b'<c r="L3" t="n"><v>1E0</v>'),
                    (b'<c r="R3" t="n"><v>4</v>', b'<c r="R3" t="n"><v>4.0</v>'),
                ):
                    assert original in value
                    value = value.replace(original, replacement)
            new.writestr(name, value)
    content = out.getvalue()
    preview = preview_source_ledger(
        session, year_id=year.id, user=user, filename="numeric.xlsx",
        content=content, mapping_version_id=mapping.id,
    )
    assert preview["mapping_counts"]["matched"] == 1
    sample = preview["sample_rows"][0]
    assert sample["account_code"] == "8161"
    assert sample["detail_codes"] == ["1", "002", "03", "4"]
    result = confirm_source_ledger(
        session, year_id=year.id, user=user, filename="numeric.xlsx",
        content=content, preview_id=preview["preview_id"],
        file_sha256=preview["file_sha256"], mapping_version_id=mapping.id,
        request_key="numeric-source-once", acknowledge_warnings=False,
        store=SourceStore(tmp_path / "store"),
    )
    row = session.query(LedgerBalance).filter_by(
        ledger_source_version_id=result["ledger_source_version_id"]
    ).one()
    assert row.mapping_status == "matched"
    assert row.subsidiary_code == "8161"
    assert row.detail1_code == "1"
    assert row.detail2_code == "002"
    assert row.detail4_code == "4"
    assert (row.source_columns_json[4], row.source_columns_json[11], row.source_columns_json[17]) == (
        "8161.0", "1E0", "4.0"
    )


def test_preview_is_bound_to_year_actor_file_and_confirmed_mapping_version(session):
    company = Company(code="SRC", name="Synthetic source company")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(session, username="ledger-preview", password="synthetic-password")
    mapping = _seed_mapping(session, year, user)
    content = source_book_with_z_formula(
        source_row() + ("unlabelled AA value",),
        source_row(year=1403),
        source_row(account=""),
    )
    result = preview_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="source_1404.xlsx",
        content=content,
        mapping_version_id=mapping.id,
    )
    assert result["can_confirm"] is True
    assert result["target_row_count"] == 2
    assert result["importable_row_count"] == 1
    assert result["skipped_row_count"] == 1
    assert result["comparative_row_count"] == 1
    assert result["sample_rows"][0]["amounts"]["Debit"] == "9007199254740993"
    assert result["mapping_counts"] == {
        "matched": 1,
        "incomplete": 0,
        "unmatched": 0,
        "ambiguous": 0,
    }
    assert result["extension_cell_count"] == 1
    assert result["formula_cell_count"] == 1
    assert result["formula_samples"] == [
        {
            "source_row": 3,
            "column": "Z",
            "formula": "SUM(T3:T4)",
            "cached_value": "9007199254740990",
            "formula_type": None,
            "shared_index": None,
            "reference": None,
        }
    ]
    assert result["requires_acknowledgement"] is True
    assert result["issue_rows"][0]["source_row"] == 5
    assert result["extension_samples"][0]["source_row"] == 3
    assert result["extension_samples"][0]["column"] == "AA"
    stored = session.get(LedgerSourcePreview, result["preview_id"])
    assert stored is not None
    assert stored.year_id == year.id
    assert stored.user_id == user.id
    assert stored.mapping_version_id == mapping.id
    assert stored.file_hash == result["file_sha256"]
    assert stored.preview_json["fingerprint"] == result["fingerprint"]


def test_preview_refuses_a_mapping_version_from_another_year(session):
    company_a = Company(code="SRA", name="Synthetic A")
    company_b = Company(code="SRB", name="Synthetic B")
    session.add_all([company_a, company_b])
    session.flush()
    year_a = FiscalYear(company_id=company_a.id, year=1404)
    year_b = FiscalYear(company_id=company_b.id, year=1404)
    session.add_all([year_a, year_b])
    session.flush()
    user = create_user(session, username="ledger-preview-cross", password="synthetic-password")
    mapping = _seed_mapping(session, year_b, user)
    with pytest.raises(LedgerSourceError, match="نسخه نگاشت"):
        preview_source_ledger(
            session,
            year_id=year_a.id,
            user=user,
            filename="source_1404.xlsx",
            content=source_book(source_row()),
            mapping_version_id=mapping.id,
        )

def test_confirm_imports_only_valid_1404_rows_and_replays_exact_receipt(session, tmp_path):
    company = Company(code="SRC-C", name="Synthetic confirmation company")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(session, username="ledger-confirm", password="synthetic-password")
    mapping = _seed_mapping(session, year, user)
    content = source_book_with_z_formula(
        source_row() + ("unlabelled AA value",),
        source_row(year=1403),
        source_row(account=""),
    )
    preview = preview_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="source_1404.xlsx",
        content=content,
        mapping_version_id=mapping.id,
    )
    store = SourceStore(tmp_path / "source-store")
    result = confirm_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="source_1404.xlsx",
        content=content,
        preview_id=preview["preview_id"],
        file_sha256=preview["file_sha256"],
        mapping_version_id=mapping.id,
        request_key="ledger-confirm-once",
        acknowledge_warnings=True,
        store=store,
    )
    assert result["version"] == 1
    assert result["mapping_version_id"] == mapping.id
    assert result["created_by"] == user.username
    assert result["created_at"]
    assert result["row_count"] == 1
    assert result["comparative_row_count"] == 1
    assert result["skipped_row_count"] == 1
    assert result["mapping_counts"] == {
        "matched": 1,
        "incomplete": 0,
        "unmatched": 0,
        "ambiguous": 0,
    }
    assert result["extension_cell_count"] == 1
    assert result["formula_cell_count"] == 1
    assert result["replayed"] is False
    version = session.get(LedgerSourceVersion, result["ledger_source_version_id"])
    assert version is not None
    assert version.formula_cell_count == 1
    receipt = session.get(LedgerSourceReceipt, result["receipt_id"])
    assert receipt is not None
    assert receipt.request_key == "ledger-confirm-once"
    audit = session.scalars(
        select(AuditEntry).where(
            AuditEntry.year_id == year.id,
            AuditEntry.action == "ledger_source.confirmed",
        )
    ).all()
    assert len(audit) == 1
    assert audit[0].actor == user.username
    assert audit[0].payload_json == {
        "ledger_source_version_id": version.id,
        "version": 1,
        "source_document_id": version.source_document_id,
        "file_sha256": preview["file_sha256"],
        "mapping_version_id": mapping.id,
        "preview_id": preview["preview_id"],
        "request_key": "ledger-confirm-once",
        "row_count": 1,
        "comparative_row_count": 1,
        "skipped_row_count": 1,
        "mapping_counts": {
            "matched": 1,
            "incomplete": 0,
            "unmatched": 0,
            "ambiguous": 0,
        },
    }
    assert verify_chain(session) is True
    assert store.get(result["file_sha256"]) == content
    rows = session.query(LedgerBalance).filter_by(year_id=year.id).all()
    assert len(rows) == 1
    row = rows[0]
    assert row.source_row == 3
    assert row.source_sheet == "Source"
    assert row.import_version == 1
    assert row.ledger_source_version_id == version.id
    assert row.mapping_source_entry_id is not None
    assert row.mapping_status == "matched"
    assert row.mapping_candidate_entry_ids_json == [row.mapping_source_entry_id]
    assert row.period_turnover == Decimal("9007199254740990")
    assert row.statement_balance is None
    assert row.source_formulas_json == [
        {
            "column": "Z",
            "formula": "SUM(T3:T4)",
            "cached_value": "9007199254740990",
            "formula_type": None,
            "shared_index": None,
            "reference": None,
        }
    ]
    assert len(row.source_columns_json) == 26
    assert row.source_extensions_json == [
        {"column": "AA", "value": "unlabelled AA value", "formula": None}
    ]
    page = list_ledger_source_rows(
        session,
        year_id=year.id,
        version_id=version.id,
        offset=0,
        limit=10,
    )
    assert page["mapping_version_id"] == mapping.id
    [visible] = page["rows"]
    assert visible["source_values"] == row.source_columns_json
    assert visible["source_formulas"] == row.source_formulas_json
    assert visible["source_extensions"] == row.source_extensions_json
    assert visible["source_note"] == row.source_note
    assert visible["source_detail_note"] == row.source_detail_note
    assert visible["period_turnover"] == "9007199254740990"
    assert visible["statement_balance"] is None
    replay = confirm_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="source_1404.xlsx",
        content=content,
        preview_id=preview["preview_id"],
        file_sha256=preview["file_sha256"],
        mapping_version_id=mapping.id,
        request_key="ledger-confirm-once",
        acknowledge_warnings=True,
        store=store,
    )
    assert replay["replayed"] is True
    assert replay["ledger_source_version_id"] == version.id
    assert session.query(LedgerBalance).filter_by(year_id=year.id).count() == 1
    assert len(
        session.scalars(
            select(AuditEntry).where(
                AuditEntry.year_id == year.id,
                AuditEntry.action == "ledger_source.confirmed",
            )
        ).all()
    ) == 1


def test_confirm_requires_acknowledgement_and_rejects_changed_file(session, tmp_path):
    company = Company(code="SRC-A", name="Synthetic acknowledgement company")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(session, username="ledger-ack", password="synthetic-password")
    mapping = _seed_mapping(session, year, user)
    content = source_book(source_row(), source_row(year=1403))
    preview = preview_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="source_1404.xlsx",
        content=content,
        mapping_version_id=mapping.id,
    )
    store = SourceStore(tmp_path / "source-store")
    args = {
        "year_id": year.id,
        "user": user,
        "filename": "source_1404.xlsx",
        "content": content,
        "preview_id": preview["preview_id"],
        "file_sha256": preview["file_sha256"],
        "mapping_version_id": mapping.id,
        "request_key": "ledger-ack-key",
        "store": store,
    }
    with pytest.raises(LedgerSourceError, match="هشدارها"):
        confirm_source_ledger(
            session, **args, acknowledge_warnings=False
        )
    with pytest.raises(LedgerSourceConflict, match="یکسان نیست"):
        confirm_source_ledger(
            session,
            **{**args, "content": content + b"changed"},
            acknowledge_warnings=True,
        )
    assert session.query(LedgerBalance).filter_by(year_id=year.id).count() == 0


def test_ambiguous_100_rial_balance_is_persisted_once_without_a_destination(session, tmp_path):
    company = Company(code="AMB", name="Synthetic ambiguity")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(session, username="ambiguous-import", password="synthetic-password")
    mapping = _seed_mapping(session, year, user)
    session.add(
        MappingSourceEntry(
            year_id=year.id,
            mapping_version_id=mapping.id,
            source_row=3,
            account_code="008161",
            entry_type="O",
            cap_class="جاری",
            t1_code="01",
            t4_code="004",
            note_number="13",
            note_title="Synthetic second destination",
            subnote_title="Synthetic detail",
            raw_values_json=[],
            formula_keys_json=[],
        )
    )
    session.flush()
    values = list(source_row())
    values[19:24] = ["0", "100", "0", "100", "100"]
    values[25] = "100"
    content = source_book(tuple(values))
    preview = preview_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="synthetic.xlsx",
        content=content,
        mapping_version_id=mapping.id,
    )
    assert preview["mapping_counts"]["ambiguous"] == 1
    assert preview["sample_rows"][0]["mapping"]["candidate_source_rows"] == [2, 3]
    assert preview["sample_rows"][0]["amounts"]["CLOSING"] == "100"
    result = confirm_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="synthetic.xlsx",
        content=content,
        preview_id=preview["preview_id"],
        file_sha256=preview["file_sha256"],
        mapping_version_id=mapping.id,
        request_key="ambiguous-once",
        acknowledge_warnings=True,
        store=SourceStore(tmp_path / "store"),
    )
    session.commit()
    [row] = session.query(LedgerBalance).filter_by(year_id=year.id).all()
    assert row.closing == Decimal(100)
    assert row.mapping_status == "ambiguous"
    assert row.mapping_source_entry_id is None
    assert len(row.mapping_candidate_entry_ids_json) == 2
    assert row.ledger_source_version_id == result["ledger_source_version_id"]
    page = list_ledger_source_rows(
        session, year_id=year.id, version_id=result["ledger_source_version_id"],
        offset=0, limit=20, status="ambiguous",
    )
    assert page["total"] == 1
    [visible] = page["rows"]
    assert visible["closing"] == "100"
    assert [item["note_number"] for item in visible["candidates"]] == ["12", "13"]
    assert visible["mapping_source_entry_id"] is None
    assert page["source_document_id"] == row.source_document_id



def test_incomplete_na_subnote_is_visible_but_never_allocated(session, tmp_path):
    company = Company(code="NAA", name="Synthetic unresolved subnote")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(session, username="na-subnote", password="synthetic-password")
    mapping = _seed_mapping(session, year, user)
    [entry] = session.query(MappingSourceEntry).filter_by(
        mapping_version_id=mapping.id, source_row=2
    ).all()
    entry.subnote_title = "#N/A"
    session.flush()

    content = source_book(source_row())
    preview = preview_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="synthetic.xlsx",
        content=content,
        mapping_version_id=mapping.id,
    )
    assert preview["mapping_counts"] == {
        "matched": 0,
        "incomplete": 1,
        "unmatched": 0,
        "ambiguous": 0,
    }
    result = confirm_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="synthetic.xlsx",
        content=content,
        preview_id=preview["preview_id"],
        file_sha256=preview["file_sha256"],
        mapping_version_id=mapping.id,
        request_key="na-subnote-once",
        acknowledge_warnings=True,
        store=SourceStore(tmp_path / "store"),
    )
    session.commit()
    [row] = session.query(LedgerBalance).filter_by(
        year_id=year.id, ledger_source_version_id=result["ledger_source_version_id"]
    ).all()
    assert row.mapping_status == "incomplete"
    assert row.mapping_source_entry_id is None
    assert row.mapping_candidate_entry_ids_json == [entry.id]
    page = list_ledger_source_rows(
        session,
        year_id=year.id,
        version_id=result["ledger_source_version_id"],
        offset=0,
        limit=10,
        status="incomplete",
    )
    assert page["rows"][0]["candidates"][0]["subnote_title"] == "#N/A"


def test_confirm_rejects_preview_after_user_switches_fiscal_period(session, tmp_path):
    company_a = Company(code="SWPA", name="Synthetic period A")
    company_b = Company(code="SWPB", name="Synthetic period B")
    session.add_all([company_a, company_b])
    session.flush()
    year_a = FiscalYear(company_id=company_a.id, year=1404)
    year_b = FiscalYear(company_id=company_b.id, year=1404)
    session.add_all([year_a, year_b])
    session.flush()
    user = create_user(session, username="period-switch", password="synthetic-password")
    mapping = _seed_mapping(session, year_a, user)
    content = source_book(source_row())
    preview = preview_source_ledger(
        session,
        year_id=year_a.id,
        user=user,
        filename="source_1404.xlsx",
        content=content,
        mapping_version_id=mapping.id,
    )
    with pytest.raises(LedgerSourceError, match="پیش‌نمایش"):
        confirm_source_ledger(
            session,
            year_id=year_b.id,
            user=user,
            filename="source_1404.xlsx",
            content=content,
            preview_id=preview["preview_id"],
            file_sha256=preview["file_sha256"],
            mapping_version_id=mapping.id,
            request_key="period-switch-once",
            acknowledge_warnings=False,
            store=SourceStore(tmp_path / "store"),
        )
    assert session.query(LedgerBalance).filter_by(year_id=year_b.id).count() == 0
    assert session.query(SourceDocument).filter_by(year_id=year_b.id).count() == 0


def test_confirm_rejects_preview_created_by_previous_parser_version(
    session, tmp_path, monkeypatch
):
    from aram_backend.services import ledger_source_import as ledger_source_service

    company = Company(code="PARSER-VERSION", name="Synthetic parser version")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(session, username="parser-version", password="synthetic-password")
    mapping = _seed_mapping(session, year, user)
    document_count = session.query(SourceDocument).filter_by(year_id=year.id).count()
    assert document_count == 1  # The confirmed mapping already owns a source document.
    parser_version = ledger_source_service.SOURCE_PARSER_VERSION
    content = source_book(source_row())
    monkeypatch.setattr(ledger_source_service, "SOURCE_PARSER_VERSION", "1404-source-v3")
    preview = preview_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="source_1404.xlsx",
        content=content,
        mapping_version_id=mapping.id,
    )
    monkeypatch.setattr(ledger_source_service, "SOURCE_PARSER_VERSION", parser_version)

    with pytest.raises(LedgerSourceConflict, match="نسخه تحلیل فایل تغییر کرده"):
        confirm_source_ledger(
            session,
            year_id=year.id,
            user=user,
            filename="source_1404.xlsx",
            content=content,
            preview_id=preview["preview_id"],
            file_sha256=preview["file_sha256"],
            mapping_version_id=mapping.id,
            request_key="parser-version-once",
            acknowledge_warnings=False,
            store=SourceStore(tmp_path / "store"),
        )
    assert session.query(SourceDocument).filter_by(year_id=year.id).count() == document_count
    assert session.query(LedgerBalance).filter_by(year_id=year.id).count() == 0
    assert session.query(LedgerSourceVersion).filter_by(year_id=year.id).count() == 0
    assert session.query(LedgerSourceReceipt).filter_by(year_id=year.id).count() == 0


def test_confirmed_ledger_versions_and_receipts_are_immutable_in_draft(session, tmp_path):
    company = Company(code="IMMUTABLE-SOURCE", name="Synthetic immutable source")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(session, username="immutable-source", password="synthetic-password")
    mapping = _seed_mapping(session, year, user)
    content = source_book(source_row())
    preview = preview_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="source_1404.xlsx",
        content=content,
        mapping_version_id=mapping.id,
    )
    result = confirm_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="source_1404.xlsx",
        content=content,
        preview_id=preview["preview_id"],
        file_sha256=preview["file_sha256"],
        mapping_version_id=mapping.id,
        request_key="immutable-source-once",
        acknowledge_warnings=False,
        store=SourceStore(tmp_path / "store"),
    )
    session.commit()
    engine = session.get_bind()

    with pytest.raises(
        DBAPIError, match="ledger source preview is immutable except confirmation"
    ):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE ledger_source_previews SET preview_json = '{}' "
                    "WHERE preview_id = :preview_id"
                ),
                {"preview_id": preview["preview_id"]},
            )
    with pytest.raises(DBAPIError, match="ledger source records are immutable"):
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE ledger_source_versions SET filename = 'tampered.xlsx' WHERE id = :id"),
                {"id": result["ledger_source_version_id"]},
            )
    with pytest.raises(DBAPIError, match="ledger source records are immutable"):
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE ledger_source_receipts SET request_key = 'tampered' WHERE id = :id"),
                {"id": result["receipt_id"]},
            )
    with pytest.raises(DBAPIError, match="ledger source records are immutable"):
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM ledger_source_receipts WHERE id = :id"),
                {"id": result["receipt_id"]},
            )

    # Each conflict key is exercised separately, with SQLite's default
    # non-recursive triggers. A generic FK/unique failure is not sufficient.
    receipt_table = LedgerSourceReceipt.__table__
    version_table = LedgerSourceVersion.__table__
    preview_table = LedgerSourcePreview.__table__
    attempts = (
        (receipt_table, "id", result["receipt_id"], {
            "request_key": "'different-request'", "preview_id": "'unused-preview'",
            "ledger_source_version_id": "ledger_source_version_id + 100",
        }),
        (receipt_table, "id", result["receipt_id"], {
            "id": "id + 100", "preview_id": "'unused-preview'",
            "ledger_source_version_id": "ledger_source_version_id + 100",
        }),
        (receipt_table, "id", result["receipt_id"], {
            "id": "id + 100", "request_key": "'different-request'",
            "ledger_source_version_id": "ledger_source_version_id + 100",
        }),
        (receipt_table, "id", result["receipt_id"], {
            "id": "id + 100", "request_key": "'different-request'",
            "preview_id": "'unused-preview'",
        }),
        (version_table, "id", result["ledger_source_version_id"], {"version": "version + 100"}),
        (version_table, "id", result["ledger_source_version_id"], {"id": "id + 100"}),
        (preview_table, "preview_id", preview["preview_id"], {"filename": "'tampered.xlsx'"}),
    )
    for table, pk, value, overrides in attempts:
        columns = [column.name for column in table.columns]
        projection = ", ".join(overrides.get(column, column) for column in columns)
        sql = (
            f"INSERT OR REPLACE INTO {table.name} ({', '.join(columns)}) "
            f"SELECT {projection} FROM {table.name} WHERE {pk} = :value"
        )
        with pytest.raises(DBAPIError, match="ledger source .*immutable"):
            with engine.begin() as connection:
                connection.execute(text("PRAGMA recursive_triggers=OFF"))
                connection.execute(text(sql), {"value": value})

    version = session.get(LedgerSourceVersion, result["ledger_source_version_id"])
    receipt = session.get(LedgerSourceReceipt, result["receipt_id"])
    assert version is not None and version.filename == "source_1404.xlsx"
    assert receipt is not None and receipt.request_key == "immutable-source-once"
    replay = confirm_source_ledger(
        session, year_id=year.id, user=user, filename="source_1404.xlsx",
        content=content, preview_id=preview["preview_id"], file_sha256=preview["file_sha256"],
        mapping_version_id=mapping.id, request_key="immutable-source-once",
        acknowledge_warnings=False, store=SourceStore(tmp_path / "store"),
    )
    assert replay["replayed"] is True
    assert replay["receipt_id"] == result["receipt_id"]


def test_late_import_failure_rolls_back_and_same_preview_can_be_retried(
    session, tmp_path, monkeypatch
):
    from aram_backend.services import ledger_import as ledger_import_service

    company = Company(code="LATE", name="Synthetic late failure")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(session, username="late-import", password="synthetic-password")
    mapping = _seed_mapping(session, year, user)
    content = source_book(source_row())
    preview = preview_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="source_1404.xlsx",
        content=content,
        mapping_version_id=mapping.id,
    )
    session.commit()
    store = SourceStore(tmp_path / "store")
    args = {
        "year_id": year.id,
        "user": user,
        "filename": "source_1404.xlsx",
        "content": content,
        "preview_id": preview["preview_id"],
        "file_sha256": preview["file_sha256"],
        "mapping_version_id": mapping.id,
        "request_key": "late-failure-retry",
        "acknowledge_warnings": False,
        "store": store,
    }
    original_import = ledger_import_service.import_ledger_balances

    def fail_after_one_row(session_arg, *, year_id, source_document_id, records, **kwargs):
        first = next(iter(records))
        original_import(
            session_arg,
            year_id=year_id,
            source_document_id=source_document_id,
            records=(first,),
            **kwargs,
        )
        raise RuntimeError("injected late transaction failure")

    monkeypatch.setattr(ledger_import_service, "import_ledger_balances", fail_after_one_row)
    with pytest.raises(RuntimeError, match="late transaction failure"):
        confirm_source_ledger(session, **args)
    session.rollback()
    session.expire_all()

    assert session.query(LedgerBalance).filter_by(year_id=year.id).count() == 0
    assert session.query(LedgerSourceVersion).filter_by(year_id=year.id).count() == 0
    assert session.query(LedgerSourceReceipt).filter_by(year_id=year.id).count() == 0
    assert session.query(SourceDocument).filter_by(
        year_id=year.id, file_hash=preview["file_sha256"]
    ).count() == 0
    [stored_preview] = session.query(LedgerSourcePreview).filter_by(
        preview_id=preview["preview_id"]
    ).all()
    assert stored_preview.confirmed_version_id is None
    # The immutable content-addressed blob may remain orphaned after DB rollback;
    # retry reuses and re-verifies the same hash rather than altering source bytes.
    assert store.get(preview["file_sha256"]) == content

    monkeypatch.setattr(ledger_import_service, "import_ledger_balances", original_import)
    result = confirm_source_ledger(session, **args)
    session.commit()
    assert result["replayed"] is False
    assert result["version"] == 1
    assert session.query(LedgerBalance).filter_by(
        year_id=year.id, ledger_source_version_id=result["ledger_source_version_id"]
    ).count() == 1


def _independent_source_oracle(
    mapping_content: bytes, ledger_content: bytes
) -> tuple[dict[str, int], dict[str, Decimal], dict[str, int]]:
    """Independent OpenPyXL mapping and amount oracle; never calls production resolver/parser."""
    translation = {
        ord("ي"): ord("ی"),
        ord("ك"): ord("ک"),
        ord("ـ"): None,
        ord("\u00a0"): None,
        ord("\u200b"): None,
        ord("\u200e"): None,
        ord("\u200f"): None,
        ord("\ufeff"): None,
    }
    for index in range(10):
        translation[0x06F0 + index] = 0x30 + index
        translation[0x0660 + index] = 0x30 + index
    for codepoint in range(0x20):
        if codepoint not in (0x09, 0x0A, 0x0D):
            translation[codepoint] = None
    translation[0x7F] = None

    def normal(value: object) -> str:
        return "" if value is None else str(value).translate(translation).strip()

    def normal_code(value: object) -> str:
        # Independent oracle: OpenPyXL preserves the cell's numeric-vs-text type.
        if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
            number = Decimal(str(value))
            if number.is_finite() and number == number.to_integral_value():
                return str(int(number))
            raise ValueError("non-integral code")
        return normal(value)

    def normal_text(value: object) -> str:
        return " ".join(normal(value).split()).casefold()

    mapping_book = load_workbook(
        BytesIO(mapping_content), read_only=True, data_only=True
    )
    by_account_type: dict[tuple[str, str], list[dict[str, str]]] = {}
    try:
        sheet = mapping_book["Data"]
        for values in sheet.iter_rows(min_row=2, max_col=12, values_only=True):
            if not any(value is not None and str(value).strip() for value in values):
                continue
            account = normal_code(values[0])
            entry_type = normal(values[5]).upper()
            if not account or not entry_type:
                continue
            by_account_type.setdefault((account, entry_type), []).append(
                {
                    "t1": normal_code(values[1]),
                    "cap_class": normal_text(values[2]),
                    "t4": normal_code(values[3]),
                    "note_number": normal(values[6]),
                    "note_title": normal(values[7]),
                    "subnote_title": normal(values[8]),
                }
            )
    finally:
        mapping_book.close()

    counts: Counter[str] = Counter()
    totals = {
        "OPENING": Decimal(0),
        "Debit": Decimal(0),
        "Credit": Decimal(0),
        "PERIODTURNOVER": Decimal(0),
        "CLOSING": Decimal(0),
    }
    row_counts = {"read": 0, "valid": 0, "rejected": 0}
    ledger_book = load_workbook(
        BytesIO(ledger_content), read_only=True, data_only=True, keep_links=False
    )
    try:
        sheet = ledger_book["Source"]
        for values in sheet.iter_rows(min_row=3, max_col=26, values_only=True):
            if all(value is None or value == "" for value in values):
                continue
            if int(values[6]) != 1404:
                continue
            row_counts["read"] += 1
            bad = False
            for index in (4, 5, 7, 10):
                value = values[index]
                if value is None or not str(value).strip() or str(value).startswith("#"):
                    bad = True
            for index in (4, 7, 9, 11, 13, 15, 17):
                value = values[index]
                try:
                    if isinstance(value, bool):
                        bad = True
                    elif isinstance(value, (int, float, Decimal)):
                        if len(normal_code(value)) > (64 if index in (4, 7) else 128):
                            bad = True
                except (InvalidOperation, ValueError):
                    bad = True
            amount_values: dict[int, Decimal] = {}
            for index in (19, 20, 21, 22, 23):
                value = values[index]
                if value is None or str(value).strip() == "":
                    if index != 22:
                        bad = True
                    continue
                try:
                    amount = Decimal(str(value))
                    if not amount.is_finite() or amount != amount.to_integral_value():
                        bad = True
                    else:
                        amount_values[index] = amount
                except (InvalidOperation, ValueError):
                    bad = True
            if bad:
                row_counts["rejected"] += 1
                continue
            row_counts["valid"] += 1
            for index, name in (
                (19, "OPENING"),
                (20, "Debit"),
                (21, "Credit"),
                (22, "PERIODTURNOVER"),
                (23, "CLOSING"),
            ):
                if index in amount_values:
                    totals[name] += amount_values[index]

            key = (normal_code(values[4]), normal(values[5]).upper())
            matches = []
            for candidate in by_account_type.get(key, []):
                if candidate["t1"] and candidate["t1"] != normal_code(values[11]):
                    continue
                if candidate["t4"] and candidate["t4"] != normal_code(values[17]):
                    continue
                if candidate["cap_class"] and candidate["cap_class"] != normal_text(values[3]):
                    continue
                matches.append(candidate)
            if not matches:
                status = "unmatched"
            elif len(matches) > 1:
                status = "ambiguous"
            else:
                candidate = matches[0]
                if not candidate["note_number"] or any(
                    normal(value).startswith("#")
                    for value in (
                        candidate["note_number"],
                        candidate["note_title"],
                        candidate["subnote_title"],
                    )
                ):
                    status = "incomplete"
                else:
                    status = "matched"
            counts[status] += 1
    finally:
        ledger_book.close()

    mapping_counts = {
        key: counts[key] for key in ("matched", "incomplete", "unmatched", "ambiguous")
    }
    return mapping_counts, totals, row_counts




@pytest.mark.source_t1
def test_original_1404_mapping_and_full_source_import_matches_independent_oracle(
    session, tmp_path
):
    root = Path(__file__).resolve().parents[2]
    mapping_content = (root / "data/mappings/mapping_1404.xlsx").read_bytes()
    ledger_content = (root / "data/source_ledgers/source_1404.xlsx").read_bytes()
    assert hashlib.sha256(ledger_content).hexdigest() == (
        "5b4790dce6e9ea169d61c68751bc6fd5dc390012bc14473b0298ba5aac30d044"  # pragma: allowlist secret
    )

    company = Company(code="T1REAL", name="Synthetic full-volume acceptance")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(session, username="source-full-t1", password="synthetic-password")
    store = SourceStore(tmp_path / "source-store")

    mapping_preview = preview_mapping_source(
        session,
        year_id=year.id,
        user=user,
        filename="mapping_1404.xlsx",
        content=mapping_content,
    )
    na_cells = [
        f"{issue['column']}{issue['row']}"
        for issue in mapping_preview["issues"]
        if issue["column"] == "I" and "#N/A" in issue["reason"]
    ]
    assert na_cells == ["I175", "I200", "I288", "I294", "I307", "I340", "I429"]
    assert mapping_preview["can_confirm"] is True
    mapping_receipt = confirm_mapping_source(
        session,
        year_id=year.id,
        user=user,
        preview_id=mapping_preview["preview_id"],
        file_sha256=mapping_preview["file_sha256"],
        request_key="original-mapping-t1",
        filename="mapping_1404.xlsx",
        content=mapping_content,
        store=store,
    )
    session.commit()
    mapping_version_id = mapping_receipt["mapping_version_id"]
    assert mapping_receipt["row_count"] == 497
    assert mapping_receipt["column_count"] == 18

    independent_counts, independent_totals, independent_rows = _independent_source_oracle(
        mapping_content, ledger_content
    )
    assert independent_rows == {"read": 131282, "valid": 131229, "rejected": 53}
    source_preview = preview_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="source_1404.xlsx",
        content=ledger_content,
        mapping_version_id=mapping_version_id,
    )
    assert source_preview["can_confirm"] is True
    assert source_preview["target_row_count"] == independent_rows["read"]
    assert source_preview["importable_row_count"] == independent_rows["valid"]
    assert source_preview["skipped_row_count"] == independent_rows["rejected"]
    assert source_preview["comparative_row_count"] == 121616
    assert source_preview["comparative_skipped_row_count"] == 40
    assert source_preview["invalid_year_row_count"] == 0
    assert source_preview["mapping_counts"] == independent_counts
    assert source_preview["requires_acknowledgement"] is True
    print("Independent full-file 1404 mapping statuses:", independent_counts)
    print("Independent full-file 1404 exact amount totals:", {key: str(value) for key, value in independent_totals.items()})
    print(
        "Unresolved 1404 rows:",
        independent_counts["incomplete"]
        + independent_counts["unmatched"]
        + independent_counts["ambiguous"],
    )
    print("1403 comparative rows are not mapped against the 1404 mapping version.")

    result = confirm_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="source_1404.xlsx",
        content=ledger_content,
        preview_id=source_preview["preview_id"],
        file_sha256=source_preview["file_sha256"],
        mapping_version_id=mapping_version_id,
        request_key="original-1404-full-import",
        acknowledge_warnings=True,
        store=store,
    )
    session.commit()

    version = session.get(LedgerSourceVersion, result["ledger_source_version_id"])
    assert version is not None
    assert version.row_count == 131229
    assert version.skipped_row_count == 53
    assert version.comparative_row_count == 121616
    assert version.mapping_version_id == mapping_version_id
    assert result["mapping_counts"] == independent_counts
    imported = session.query(LedgerBalance).filter_by(
        year_id=year.id, ledger_source_version_id=version.id
    )
    assert imported.count() == 131229
    database_totals = {
        "OPENING": session.query(func.sum(LedgerBalance.opening)).filter_by(
            year_id=year.id, ledger_source_version_id=version.id
        ).scalar(),
        "Debit": session.query(func.sum(LedgerBalance.debit)).filter_by(
            year_id=year.id, ledger_source_version_id=version.id
        ).scalar(),
        "Credit": session.query(func.sum(LedgerBalance.credit)).filter_by(
            year_id=year.id, ledger_source_version_id=version.id
        ).scalar(),
        "PERIODTURNOVER": session.query(func.sum(LedgerBalance.period_turnover)).filter_by(
            year_id=year.id, ledger_source_version_id=version.id
        ).scalar(),
        "CLOSING": session.query(func.sum(LedgerBalance.closing)).filter_by(
            year_id=year.id, ledger_source_version_id=version.id
        ).scalar(),
    }
    assert {key: Decimal(str(value or 0)) for key, value in database_totals.items()} == independent_totals
    sample = imported.order_by(LedgerBalance.source_row).first()
    assert sample is not None
    assert len(sample.source_columns_json) == 26
    assert sample.source_formulas_json
    assert sample.statement_balance is None
    assert imported.filter(LedgerBalance.statement_balance.is_not(None)).count() == 0
    assert session.query(
        func.count(func.distinct(LedgerBalance.source_row))
    ).filter_by(year_id=year.id, ledger_source_version_id=version.id).scalar() == 131229

    persisted_counts = dict(
        session.query(LedgerBalance.mapping_status, func.count())
        .filter_by(year_id=year.id, ledger_source_version_id=version.id)
        .group_by(LedgerBalance.mapping_status)
        .all()
    )
    assert {key: persisted_counts.get(key, 0) for key in independent_counts} == independent_counts
    assert session.query(LedgerBalance).filter(
        LedgerBalance.year_id == year.id,
        LedgerBalance.ledger_source_version_id == version.id,
        LedgerBalance.mapping_status != "matched",
        LedgerBalance.mapping_source_entry_id.is_not(None),
    ).count() == 0

    na_ids = session.scalars(
        select(MappingSourceEntry.id).where(
            MappingSourceEntry.mapping_version_id == mapping_version_id,
            MappingSourceEntry.subnote_title == "#N/A",
        )
    ).all()
    assert len(na_ids) == 7
    assert session.query(LedgerBalance).filter(
        LedgerBalance.year_id == year.id,
        LedgerBalance.ledger_source_version_id == version.id,
        LedgerBalance.mapping_source_entry_id.in_(na_ids),
    ).count() == 0

    source_document = session.get(SourceDocument, version.source_document_id)
    assert source_document is not None
    assert source_document.file_hash == source_preview["file_sha256"]
    assert source_document.filename == "source_1404.xlsx"
    assert store.get(source_preview["file_sha256"]) == ledger_content
    assert store.get(mapping_receipt["file_sha256"]) == mapping_content

    replay = confirm_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="source_1404.xlsx",
        content=ledger_content,
        preview_id=source_preview["preview_id"],
        file_sha256=source_preview["file_sha256"],
        mapping_version_id=mapping_version_id,
        request_key="original-1404-full-import",
        acknowledge_warnings=True,
        store=store,
    )
    session.commit()
    assert replay["replayed"] is True
    assert replay["ledger_source_version_id"] == version.id
    assert imported.count() == 131229


def test_postgres_exact_rial_source_import_replay(postgres_session, tmp_path):
    session = postgres_session
    company = Company(code=f"PG{uuid4().hex[:8]}", name="Synthetic PostgreSQL source")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(
        session,
        username=f"pg-source-{uuid4().hex[:8]}",
        password="synthetic-password",  # pragma: allowlist secret
    )
    mapping = _seed_mapping(session, year, user)
    content = source_book(source_row())
    preview = preview_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="postgres-source.xlsx",
        content=content,
        mapping_version_id=mapping.id,
    )
    store = SourceStore(tmp_path / "postgres-source-store")
    args = {
        "year_id": year.id,
        "user": user,
        "filename": "postgres-source.xlsx",
        "content": content,
        "preview_id": preview["preview_id"],
        "file_sha256": preview["file_sha256"],
        "mapping_version_id": mapping.id,
        "request_key": "postgres-exact-rial-replay",
        "acknowledge_warnings": False,
        "store": store,
    }
    result = confirm_source_ledger(session, **args)
    session.commit()

    [row] = session.query(LedgerBalance).filter_by(
        year_id=year.id, ledger_source_version_id=result["ledger_source_version_id"]
    ).all()
    assert row.debit == Decimal("9007199254740993")
    assert row.credit == Decimal("3")
    assert row.closing == Decimal("9007199254740990")
    assert row.mapping_status == "matched"
    page = list_ledger_source_rows(
        session,
        year_id=year.id,
        version_id=result["ledger_source_version_id"],
        offset=0,
        limit=10,
        status="matched",
    )
    assert page["rows"][0]["debit"] == "9007199254740993"
    assert page["rows"][0]["candidates"][0]["note_number"] == "12"

    replay = confirm_source_ledger(session, **args)
    session.commit()
    assert replay["replayed"] is True
    assert replay["ledger_source_version_id"] == result["ledger_source_version_id"]
    assert session.query(LedgerBalance).filter_by(
        year_id=year.id, ledger_source_version_id=result["ledger_source_version_id"]
    ).count() == 1
    session.commit()
    engine = session.get_bind()
    with pytest.raises(
        DBAPIError, match="ledger source preview is immutable except confirmation"
    ):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE ledger_source_previews SET preview_json = '{}' "
                    "WHERE preview_id = :preview_id"
                ),
                {"preview_id": preview["preview_id"]},
            )
    with pytest.raises(DBAPIError, match="ledger source records are immutable"):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE ledger_source_versions SET filename = 'tampered.xlsx' "
                    "WHERE id = :id"
                ),
                {"id": result["ledger_source_version_id"]},
            )
    with pytest.raises(DBAPIError, match="ledger source records are immutable"):
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE ledger_source_receipts SET request_key = 'tampered' WHERE id = :id"),
                {"id": result["receipt_id"]},
            )
    with pytest.raises(DBAPIError, match="ledger source records are immutable"):
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM ledger_source_receipts WHERE id = :id"),
                {"id": result["receipt_id"]},
            )


    # TRUNCATE must fail even when there is no sealed workspace.
    with pytest.raises(DBAPIError, match="ledger source records are immutable"):
        with engine.begin() as connection:
            connection.execute(text("TRUNCATE ledger_source_receipts"))
    from aram_backend.db_triggers import expected_trigger_names, installed_trigger_names

    assert {
        "aram_immutable_ledger_source_versions_truncate",
        "aram_immutable_ledger_source_receipts_truncate",
        "aram_immutable_ledger_source_previews_truncate",
    } <= expected_trigger_names("postgresql") & installed_trigger_names(engine)
    after = confirm_source_ledger(session, **args)
    assert after["replayed"] is True
    assert after["receipt_id"] == result["receipt_id"]


def test_postgres_serializes_concurrent_source_imports_and_replays_same_request(
    postgres_session, tmp_path
):
    _assert_concurrent_source_imports(postgres_session, tmp_path)


def test_sqlite_serializes_concurrent_source_imports_and_replays_same_request(session, tmp_path):
    _assert_concurrent_source_imports(session, tmp_path)


def _assert_concurrent_source_imports(session, tmp_path):
    company = Company(code=f"CONC{uuid4().hex[:8]}", name="Synthetic concurrent source")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(
        session,
        username=f"pg-concurrent-{uuid4().hex[:8]}",
        password="synthetic-password",  # pragma: allowlist secret
    )
    mapping = _seed_mapping(session, year, user)
    first_row = source_row()
    second_row = list(source_row())
    second_row[10] = "Distinct concurrent account name"
    first_content = source_book(first_row)
    second_content = source_book(second_row)
    first_preview = preview_source_ledger(
        session, year_id=year.id, user=user, filename="first.xlsx",
        content=first_content, mapping_version_id=mapping.id,
    )
    second_preview = preview_source_ledger(
        session, year_id=year.id, user=user, filename="second.xlsx",
        content=second_content, mapping_version_id=mapping.id,
    )
    year_id = year.id
    mapping_version_id = mapping.id
    detached_user = User(id=user.id, username=user.username)
    session.commit()

    factory = sessionmaker(bind=session.get_bind(), expire_on_commit=False)
    store = SourceStore(tmp_path / "concurrent-source-store")

    def confirm(preview, content, key, barrier):
        db = factory()
        try:
            barrier.wait(timeout=10)
            result = confirm_source_ledger(
                db,
                year_id=year_id,
                user=detached_user,
                filename=preview["filename"],
                content=content,
                preview_id=preview["preview_id"],
                file_sha256=preview["file_sha256"],
                mapping_version_id=mapping_version_id,
                request_key=key,
                acknowledge_warnings=False,
                store=store,
            )
            db.commit()
            return result
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first_future = pool.submit(
            confirm, first_preview, first_content, "parallel-first", barrier
        )
        second_future = pool.submit(
            confirm, second_preview, second_content, "parallel-second", barrier
        )
        first_result = first_future.result(timeout=60)
        second_result = second_future.result(timeout=60)

    assert {first_result["version"], second_result["version"]} == {1, 2}
    assert first_result["replayed"] is False
    assert second_result["replayed"] is False
    assert session.query(LedgerSourceVersion).filter_by(year_id=year_id).count() == 2
    assert session.query(LedgerBalance).filter_by(year_id=year_id).count() == 2

    replay_preview = preview_source_ledger(
        session, year_id=year_id, user=detached_user, filename="first.xlsx",
        content=first_content, mapping_version_id=mapping_version_id,
    )
    session.commit()
    replay_barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        replay_futures = [
            pool.submit(
                confirm,
                replay_preview,
                first_content,
                "parallel-replay",
                replay_barrier,
            )
            for _ in range(2)
        ]
        replay_results = [future.result(timeout=60) for future in replay_futures]

    assert {result["version"] for result in replay_results} == {3}
    assert sorted(result["replayed"] for result in replay_results) == [False, True]
    assert len({result["receipt_id"] for result in replay_results}) == 1
    assert len({result["ledger_source_version_id"] for result in replay_results}) == 1
    assert session.query(LedgerSourceVersion).filter_by(year_id=year_id).count() == 3
    assert session.query(LedgerBalance).filter_by(year_id=year_id).count() == 3
    assert session.query(LedgerSourceReceipt).filter_by(year_id=year_id).count() == 3


def test_ledger_confirm_reloads_fiscal_year_status_before_writing(session, tmp_path):
    company = Company(code="SRC-STATUS", name="Synthetic status race")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(
        session,
        username="source-status-user",
        password="synthetic-password",  # pragma: allowlist secret
    )
    mapping = _seed_mapping(session, year, user)
    content = source_book(source_row())
    preview = preview_source_ledger(
        session,
        year_id=year.id,
        user=user,
        filename="status-source.xlsx",
        content=content,
        mapping_version_id=mapping.id,
    )
    session.commit()

    other_factory = sessionmaker(bind=session.get_bind(), expire_on_commit=False)
    other = other_factory()
    try:
        other.execute(
            update(FiscalYear)
            .where(FiscalYear.id == year.id)
            .values(status=FiscalYearStatus.APPROVED)
        )
        other.commit()
    finally:
        other.close()

    with pytest.raises(LedgerSourceConflict, match="پیش‌نویس"):
        confirm_source_ledger(
            session,
            year_id=year.id,
            user=user,
            filename="status-source.xlsx",
            content=content,
            preview_id=preview["preview_id"],
            file_sha256=preview["file_sha256"],
            mapping_version_id=mapping.id,
            request_key="status-race",
            acknowledge_warnings=False,
            store=SourceStore(tmp_path / "status-store"),
        )
    assert session.query(LedgerSourceVersion).filter_by(year_id=year.id).count() == 0
    assert session.query(LedgerBalance).filter_by(year_id=year.id).count() == 0


def test_mapping_confirm_reloads_fiscal_year_status_before_writing(session, tmp_path):
    company = Company(code="MAP-STATUS", name="Synthetic mapping status race")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    user = create_user(
        session,
        username="mapping-status-user",
        password="synthetic-password",  # pragma: allowlist secret
    )
    content = mapping_source_book()
    preview = preview_mapping_source(
        session,
        year_id=year.id,
        user=user,
        filename="mapping-status.xlsx",
        content=content,
    )
    session.commit()

    other_factory = sessionmaker(bind=session.get_bind(), expire_on_commit=False)
    other = other_factory()
    try:
        other.execute(
            update(FiscalYear)
            .where(FiscalYear.id == year.id)
            .values(status=FiscalYearStatus.APPROVED)
        )
        other.commit()
    finally:
        other.close()

    with pytest.raises(MappingSourceError, match="پیش‌نویس"):
        confirm_mapping_source(
            session,
            year_id=year.id,
            user=user,
            preview_id=preview["preview_id"],
            file_sha256=preview["file_sha256"],
            request_key="mapping-status-race",
            filename="mapping-status.xlsx",
            content=content,
            store=SourceStore(tmp_path / "mapping-status-store"),
        )
    assert session.query(MappingSourceVersion).filter_by(year_id=year.id).count() == 0
