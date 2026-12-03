"""D-06 acceptance: content-addressed source storage + hash-verified re-import."""

from __future__ import annotations

import hashlib
import io

import pytest
from openpyxl import Workbook

from aram_backend.ingestion import register_source_document
from aram_backend.ledger_parser import parse_general_ledger, parse_ledger
from aram_backend.models import Company, FiscalYear, SourceFile
from aram_backend.services.source_store import SourceStore, SourceStoreError


def _xlsx_bytes():
    wb = Workbook()
    ws = wb.active
    ws.title = "Source"
    ws.append(["source ledger"])
    ws.append(
        [
            "حساب",
            "kol",
            "ACCOUNT_NAME",
            "year",
            "نوع",
            "T1_CODE",
            "T2_CODE",
            "T3_CODE",
            "T4_CODE",
            "OPENING",
            "Debit",
            "Credit",
            "CLOSING",
        ]
    )
    ws.append(["0101", "14", "نمونه", 1404, "O", None, None, None, None, 0, 100, 0, 100])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def _make_year(session):
    company = Company(code="SRC", name="شرکت")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    return year


class TestSourceStore:
    def test_put_get_roundtrip(self, tmp_path):
        store = SourceStore(tmp_path / "store")
        content = b"immutable source bytes"
        stored = store.put(content)
        assert stored.sha256 == hashlib.sha256(content).hexdigest()
        assert stored.size == len(content)
        assert store.get(stored.sha256) == content

    def test_put_idempotent(self, tmp_path):
        store = SourceStore(tmp_path / "store")
        a = store.put(b"same")
        b = store.put(b"same")
        assert a.sha256 == b.sha256
        assert a.stored_path == b.stored_path

    def test_empty_rejected(self, tmp_path):
        with pytest.raises(SourceStoreError):
            SourceStore(tmp_path).put(b"")

    def test_corruption_detected(self, tmp_path):
        store = SourceStore(tmp_path / "store")
        stored = store.put(b"original")
        # Tamper with the stored bytes; the hash check must fail loudly.
        from pathlib import Path

        Path(stored.stored_path).write_bytes(b"tampered")
        with pytest.raises(SourceStoreError):
            store.get(stored.sha256)

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(SourceStoreError):
            SourceStore(tmp_path).get("0" * 64)


class TestRegistrationWithStore:
    def test_bytes_persisted_and_reimport_matches_hash(self, session, tmp_path):
        year = _make_year(session)
        store = SourceStore(tmp_path / "store")
        content = _xlsx_bytes()
        source = register_source_document(
            session,
            year_id=year.id,
            filename="ledger.xlsx",
            document_type="general_ledger",
            content=content,
            store=store,
        )
        session.commit()
        assert source.source_file_hash == hashlib.sha256(content).hexdigest()
        assert not hasattr(source, "content")  # metadata-only model (accepted contract)
        sf = session.get(SourceFile, source.source_file_hash)
        assert sf is not None and sf.size == len(content)
        # Re-import from the stored bytes: hash matches and rows parse identically.
        retrieved = store.get(source.source_file_hash)
        assert hashlib.sha256(retrieved).hexdigest() == source.file_hash
        original = list(parse_general_ledger(content))
        again = list(parse_ledger(retrieved, "ledger.xlsx"))
        assert again == original

    def test_without_store_backward_compatible(self, session):
        year = _make_year(session)
        source = register_source_document(
            session,
            year_id=year.id,
            filename="ledger.xlsx",
            document_type="general_ledger",
            content=_xlsx_bytes(),
        )
        session.commit()
        assert source.source_file_hash is None
