"""Operational period contract: no zero-fill, cross-company join or old version."""

from decimal import Decimal

import pytest

from aram_backend.models import (
    Company,
    FinancialStatement,
    FiscalYear,
    NoteDefinition,
    StatementLine,
    StatementType,
)
from aram_backend.services.statement_export import collect_export
from aram_backend.services.statement_presentation import collect_statement_presentation
from aram_backend.statement_api import list_statements


def _year(session, company, year):
    fy = FiscalYear(company_id=company.id, year=year)
    session.add(fy)
    session.flush()
    return fy


def _statement(
    session, fy, value, *, version=1, section="Assets", note="10", stype=StatementType.BALANCE_SHEET
):
    # Use the enum by its persisted code, not a company-specific label.
    definition = NoteDefinition(
        year_id=fy.id,
        note_number=note,
        title=f"title-{fy.year}-{version}",
        version=version,
        configuration_json={"statement": "BS", "section": section},
    )
    session.add(definition)
    session.flush()
    statement = FinancialStatement(year_id=fy.id, statement_type=stype, version=version)
    session.add(statement)
    session.flush()
    line = StatementLine(
        statement_id=statement.id,
        line_order=1,
        line_label=definition.title,
        target_note_id=definition.id,
        mapped_total=Decimal(value) if value is not None else None,
    )
    session.add(line)
    session.flush()
    return line


@pytest.fixture
def years(session):
    company = Company(code="periods", name="Synthetic")
    session.add(company)
    session.flush()
    return _year(session, company, 1404), _year(session, company, 1403)


def _line(session, year):
    return collect_statement_presentation(session, year.id)[0]["lines"][0]


def test_api_and_export_share_latest_exact_period_values(session, years):
    current, prior = years
    _statement(session, current, "1")
    new = _statement(session, current, "9007199254740993", version=2)
    _statement(session, prior, "2")
    old = _statement(session, prior, "-1500000", version=2)
    api = list_statements(current.id, session)["statements"]
    assert api == collect_export(session, current.id)["statements"]
    assert len(api) == 1 and api[0]["version"] == 2
    periods = api[0]["lines"][0]["periods"]
    assert periods["current"]["value_rial"] == "9007199254740993"
    assert periods["comparative"]["value_rial"] == "-1500000"
    assert periods["comparative"]["value_million"] == -2
    assert periods["current"]["provenance"]["line_id"] == new.id
    assert periods["comparative"]["provenance"]["line_id"] == old.id
    assert periods["comparative"]["basis"] == "persisted_statement"
    assert periods["comparative"]["year"] == 1403


@pytest.mark.parametrize("value,status", [("0", "available"), (None, "missing_value")])
def test_real_zero_and_null_are_distinct(session, years, value, status):
    current, prior = years
    _statement(session, current, "100")
    source = _statement(session, prior, value)
    period = _line(session, current)["periods"]["comparative"]
    assert period["status"] == status
    assert period["value_rial"] == value
    assert period["provenance"]["line_id"] == source.id


def test_missing_statement_and_note_never_become_zero(session, years):
    current, prior = years
    _statement(session, current, "100")
    assert _line(session, current)["periods"]["comparative"]["status"] == "missing_statement"
    _statement(session, prior, "200", note="other")
    payload = collect_statement_presentation(session, current.id)[0]
    assert payload["lines"][0]["periods"]["comparative"]["status"] == "missing_note"
    assert payload["lines"][0]["periods"]["comparative"]["value_rial"] is None
    assert payload["unmatched_comparative_lines"][0]["comparative"]["value_rial"] == "200"


def test_section_change_does_not_pair_by_label_or_note_alone(session, years):
    current, prior = years
    _statement(session, current, "100")
    _statement(session, prior, "200", section="Liabilities")
    assert _line(session, current)["periods"]["comparative"]["status"] == "missing_note"


def test_other_company_prior_is_never_used(session):
    one, two = Company(code="one", name="one"), Company(code="two", name="two")
    session.add_all([one, two])
    session.flush()
    current = _year(session, one, 1404)
    other = _year(session, two, 1403)
    _statement(session, current, "100")
    _statement(session, other, "999")
    period = _line(session, current)["periods"]["comparative"]
    assert period["status"] == "missing_year"
    assert period["year_id"] is None and period["value_rial"] is None


def test_ambiguous_identity_is_not_arbitrarily_selected(session, years):
    current, prior = years
    _statement(session, current, "100")
    original = _statement(session, prior, "200")
    session.add(
        StatementLine(
            statement_id=original.statement_id,
            line_order=2,
            line_label="duplicate",
            target_note_id=original.target_note_id,
            mapped_total=Decimal(300),
        )
    )
    session.flush()
    result = collect_statement_presentation(session, current.id)[0]
    assert result["lines"][0]["periods"]["comparative"]["status"] == "ambiguous_identity"
    assert len(result["unmatched_comparative_lines"]) == 2


def test_no_target_identity_is_explicit_and_get_does_not_build(session, years):
    current, prior = years
    line = _statement(session, current, "100")
    _statement(session, prior, "200")
    line.target_note_id = None
    session.flush()
    session.expire(line, ["target_note"])
    count = session.query(FinancialStatement).count()
    assert _line(session, current)["periods"]["comparative"]["status"] == "missing_identity"
    assert session.query(FinancialStatement).count() == count


def test_unknown_year_is_refused(session):
    with pytest.raises(ValueError, match="does not exist"):
        collect_statement_presentation(session, 123)
