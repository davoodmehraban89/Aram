"""Real build path: comparative presentation belongs to the current version."""

from sqlalchemy.orm import Session

from aram_backend.ingestion import register_source_document
from aram_backend.models import FiscalYear, FiscalYearStatus, LedgerBalance
from aram_backend.services.statement_build import build_statements
from aram_backend.services.statement_presentation import collect_statement_presentation
from test_statement_build import _balance, _map, _note, _setup


def _seed(session, *, build_prior=True):
    current, source = _setup(session)
    prior = FiscalYear(company_id=current.company_id, year=1403)
    session.add(prior)
    session.flush()
    prior_source = register_source_document(
        session,
        year_id=prior.id,
        filename="source_1403.xlsx",
        document_type="general_ledger",
        content=b"prior-year-period-binding-source",
    )
    for year, document, amount in (
        (prior, prior_source, 200),
        (current, source, 9007199254740993),
    ):
        note = _note(session, year, "6", "Synthetic", "BS", "Assets")
        _map(session, year, "148348", note)
        _balance(session, year, document, "148348", amount, 3)
    session.flush()
    if build_prior:
        build_statements(session, prior.id, statement_types=("BS",))
    build_statements(session, current.id, statement_types=("BS",))
    session.commit()
    return current, prior, prior_source


def _collect(session, year):
    return collect_statement_presentation(session, year.id)[0]


def test_locked_current_keeps_prior_build_and_exact_amount(session):
    current, prior, source = _seed(session)
    before = _collect(session, current)
    current.status = FiscalYearStatus.APPROVED
    session.commit()
    current.status = FiscalYearStatus.LOCKED
    session.commit()
    session.add(
        LedgerBalance(
            year_id=prior.id,
            source_document_id=source.id,
            source_sheet="Next",
            source_row=9,
            import_version=2,
            account_full_code="148348",
            account_name="Next",
            general_code="14",
            subsidiary_code="8348",
            opening=0,
            debit=300,
            credit=0,
            closing=300,
        )
    )
    session.flush()
    build_statements(session, prior.id, statement_types=("BS",))
    session.commit()
    with Session(session.get_bind()) as fresh:
        assert _collect(fresh, current) == before
    periods = before["lines"][0]["periods"]
    assert periods["current"]["value_rial"] == "9007199254740993"
    assert periods["comparative"]["value_rial"] == "200"
    assert before["period_binding"] == "captured"
    before["lines"].clear()
    assert _collect(session, current)["lines"]


def test_missing_prior_is_fixed_until_new_current_build(session):
    current, prior, _ = _seed(session, build_prior=False)
    before = _collect(session, current)
    assert before["lines"][0]["periods"]["comparative"]["status"] == "missing_statement"
    build_statements(session, prior.id, statement_types=("BS",))
    session.commit()
    assert _collect(session, current) == before
    build_statements(session, current.id, statement_types=("BS",))
    session.commit()
    assert _collect(session, current)["lines"][0]["periods"]["comparative"]["value_rial"] == "200"


def test_legacy_protected_binding_unknown_and_draft_preview_explicit(session):
    current, _, _ = _seed(session)
    from sqlalchemy import select

    from aram_backend.models import FinancialStatement

    statement = session.scalar(
        select(FinancialStatement).where(FinancialStatement.year_id == current.id)
    )
    # A genuinely legacy version is inserted without evidence, not erased.
    from aram_backend.models import StatementLine

    legacy = FinancialStatement(
        year_id=current.id, statement_type=statement.statement_type, version=2
    )
    session.add(legacy)
    session.flush()
    original = statement.lines[0]
    session.add(
        StatementLine(
            statement_id=legacy.id,
            line_order=0,
            line_label=original.line_label,
            target_note_id=original.target_note_id,
            mapped_total=original.mapped_total,
        )
    )
    session.commit()
    preview = _collect(session, current)
    assert preview["period_binding"] == "legacy_unbound"
    assert preview["lines"][0]["periods"]["comparative"]["value_rial"] == "200"
    current.status = FiscalYearStatus.APPROVED
    session.commit()
    protected = _collect(session, current)
    assert protected["lines"][0]["periods"]["comparative"]["status"] == "historical_binding_unknown"
    assert protected["lines"][0]["periods"]["comparative"]["value_rial"] is None
    assert protected["unmatched_comparative_lines"] == []


def test_bound_contract_survives_note_identity_edit_and_matches_export(session):
    from sqlalchemy import select

    from aram_backend.models import NoteDefinition
    from aram_backend.services.statement_export import collect_export
    from aram_backend.statement_api import list_statements

    current, prior, _ = _seed(session)
    before = _collect(session, current)
    note = session.scalar(select(NoteDefinition).where(NoteDefinition.year_id == prior.id))
    note.note_number = "changed"
    note.configuration_json = {"statement": "BS", "section": "Equity"}
    session.commit()
    assert _collect(session, current) == before
    assert (
        collect_export(session, current.id)["statements"]
        == list_statements(current.id, session)["statements"]
    )
