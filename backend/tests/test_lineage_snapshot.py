"""Old statement evidence must not follow later imports or mapping edits."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.ingestion import register_source_document
from aram_backend.models import LedgerBalance, MappingRule
from aram_backend.services.statement_build import build_statements, drill_down
from test_statement_build import _balance, _map, _note, _setup


def test_reimport_and_mapping_edits_do_not_rewrite_lineage(session):
    year, source = _setup(session)
    note = _note(session, year, "6", "Original", "BS", "Assets")
    _map(session, year, "148348", note)
    _balance(session, year, source, "148348", 9007199254740993, 3)
    session.flush()
    statement = build_statements(session, year.id, statement_types=("BS",)).statements[0]
    session.flush()
    line_id = statement.lines[0].id
    session.commit()
    before = drill_down(session, line_id)
    newer = register_source_document(
        session,
        year_id=year.id,
        filename="second.csv",
        document_type="general_ledger",
        content=b"second",
    )
    session.flush()
    session.add(
        LedgerBalance(
            year_id=year.id,
            source_document_id=newer.id,
            source_sheet="New",
            source_row=9,
            import_version=2,
            account_full_code="148348",
            account_name="New",
            general_code="14",
            subsidiary_code="8348",
            opening=0,
            debit=250,
            credit=0,
            closing=250,
        )
    )
    session.commit()
    assert drill_down(session, line_id) == before
    assert before["accounts"][0]["effective_balance"] == "9007199254740993"
    assert before["lineage_status"] == "captured"
    newer_statement = build_statements(session, year.id, statement_types=("BS",)).statements[0]
    session.flush()
    assert (
        drill_down(session, newer_statement.lines[0].id)["accounts"][0]["effective_balance"]
        == "250"
    )
    rule = session.scalar(select(MappingRule).where(MappingRule.year_id == year.id))
    rule.account_code = "different"
    note.title = "Renamed"
    session.commit()
    with Session(session.get_bind()) as fresh:
        assert drill_down(fresh, line_id) == before


def test_legacy_line_has_unknown_evidence_not_live_source(session):
    year, source = _setup(session)
    note = _note(session, year, "6", "Original", "BS", "Assets")
    _map(session, year, "148348", note)
    _balance(session, year, source, "148348", 100, 3)
    session.flush()
    from aram_backend.models import FinancialStatement, StatementLine, StatementType

    statement = FinancialStatement(
        year_id=year.id, statement_type=StatementType.BALANCE_SHEET, version=1
    )
    session.add(statement)
    session.flush()
    line = StatementLine(
        statement_id=statement.id,
        line_order=0,
        line_label="Legacy",
        target_note_id=note.id,
        mapped_total=100,
    )
    session.add(line)
    session.commit()
    result = drill_down(session, line.id)
    assert result["lineage_status"] == "unknown"
    assert result["accounts"] == []
    assert result["mapped_total"] == "100"


def test_snapshot_includes_rounding_mapping_and_adjustment_evidence(session):
    from aram_backend.domain.adjustment import Adjustment

    year, source = _setup(session)
    note = _note(session, year, "6", "Original", "BS", "Assets")
    note.configuration_json = {**note.configuration_json, "rounding_unit": "row"}
    _map(session, year, "148348", note)
    _balance(session, year, source, "148348", 2500000, 3)
    session.flush()
    adj = Adjustment(
        note_number="6",
        statement="BS",
        amount_mr=-1,
        kind="derived",
        reason="Synthetic reason",
        evidence="Synthetic document",
    )
    statement = build_statements(
        session, year.id, statement_types=("BS",), adjustments=(adj,)
    ).statements[0]
    session.flush()
    result = drill_down(session, statement.lines[0].id)
    assert result["mapped_total"] == "2000000"
    context = result["build_context"]
    assert context["note_configuration"]["rounding_unit"] == "row"
    assert context["mapping_rules"][0]["version"] == 1
    assert context["adjustments"][0]["evidence"] == "Synthetic document"
    assert result["accounts"][0]["source"]["file_hash"] == source.file_hash
    result["accounts"].clear()
    assert drill_down(session, statement.lines[0].id)["accounts"]
