"""Build input attestation is stable for unchanged evaluated inputs."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.models import LedgerBalance
from aram_backend.services.statement_build import build_statements
from test_statement_build import _balance, _map, _note, _setup


def _seed(session):
    year, source = _setup(session)
    note = _note(session, year, "6", "Synthetic", "BS", "Assets")
    _map(session, year, "148348", note)
    _balance(session, year, source, "148348", 9007199254740993, 3)
    session.flush()
    return year, note


def _build(session, year):
    statement = build_statements(session, year.id, statement_types=("BS",)).statements[0]
    session.commit()
    return statement.presentation_json["build_manifest"]


def test_manifest_stable_across_versions_and_fresh_session(session):
    year, _ = _seed(session)
    first = _build(session, year)
    assert _build(session, year) == first
    assert first["inputs"]["manual_inputs"]["consumed"] == []
    assert first["inputs"]["pack_origin"]["status"] == "unknown"
    assert first["inputs"]["ledger"]["count"] == 1
    assert first["inputs"]["sources"][0]["file_hash"]
    with Session(session.get_bind()) as fresh:
        assert _build(fresh, year) == first


def test_exact_input_and_configuration_change_new_digest(session):
    year, note = _seed(session)
    first = _build(session, year)
    row = session.scalar(select(LedgerBalance).where(LedgerBalance.year_id == year.id))
    row.closing += 1
    session.flush()
    second = _build(session, year)
    assert second["inputs"]["ledger"]["sha256"] != first["inputs"]["ledger"]["sha256"]
    assert second["sha256"] != first["sha256"]
    note.configuration_json = {**note.configuration_json, "rounding_unit": "row"}
    session.flush()
    assert _build(session, year)["sha256"] != second["sha256"]


def test_canonical_order_exact_values_and_payload_tamper(session):
    from decimal import Decimal

    from aram_backend.services.build_manifest import _json, ledger_digest, verify_manifest

    year, _ = _seed(session)
    manifest = _build(session, year)
    assert verify_manifest(manifest)
    assert _json({"b": 2, "a": Decimal("9007199254740993")}) == _json(
        {"a": "9007199254740993", "b": 2}
    )
    rows = list(session.scalars(select(LedgerBalance)))
    assert ledger_digest(rows) == ledger_digest(reversed(rows))
    manifest["inputs"]["ledger"]["count"] = 999
    assert not verify_manifest(manifest)


def test_frozen_missing_source_is_unknown_not_build_failure(tmp_path):
    from aram_backend.services.build_manifest import _module_evidence

    assert _module_evidence(tmp_path / "absent.py") == {"status": "unavailable", "sha256": None}


def test_manifest_rollback_does_not_publish_partial_version(session):
    from aram_backend.models import FinancialStatement
    from aram_backend.services.build_manifest import verify_manifest

    year, _ = _seed(session)
    first = _build(session, year)
    build_statements(session, year.id, statement_types=("BS",))
    session.rollback()
    statements = list(session.scalars(select(FinancialStatement)))
    assert len(statements) == 1
    assert statements[0].presentation_json["build_manifest"] == first
    assert verify_manifest(first)
