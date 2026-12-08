"""Sealed build evidence is immutable even while its fiscal year is Draft."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from aram_backend.models import StatementLine
from aram_backend.services.statement_build import build_statements, drill_down
from test_statement_build import _balance, _map, _note, _setup


def _built(session):
    year, source = _setup(session)
    note = _note(session, year, "6", "Synthetic", "BS", "Assets")
    _map(session, year, "148348", note)
    _balance(session, year, source, "148348", 100, 3)
    session.flush()
    statement = build_statements(session, year.id, statement_types=("BS",)).statements[0]
    session.flush()
    line = statement.lines[0]
    session.commit()
    return year.id, statement.id, line.id


@pytest.mark.parametrize(
    "operation",
    [
        "line_payload",
        "line_total",
        "statement_payload",
        "delete_line",
        "delete_statement",
        "insert_line",
    ],
)
def test_orm_rejects_sealed_changes(session, operation):
    from aram_backend.models import FinancialStatement

    _, statement_id, line_id = _built(session)
    line = session.get(StatementLine, line_id)
    statement = session.get(FinancialStatement, statement_id)
    before = drill_down(session, line_id)
    if operation == "line_payload":
        line.lineage_json = {"forged": True}
    elif operation == "line_total":
        line.mapped_total = 999
    elif operation == "statement_payload":
        statement.presentation_json = None
    elif operation == "delete_line":
        session.delete(line)
    elif operation == "delete_statement":
        session.delete(statement)
    else:
        session.add(
            StatementLine(
                statement_id=statement_id, line_order=99, line_label="forged", mapped_total=9
            )
        )
    with pytest.raises(ValueError, match="captured statement"):
        session.commit()
    session.rollback()
    assert drill_down(session, line_id) == before


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE statement_lines SET lineage_json=NULL WHERE id=:lid",
        "UPDATE statement_lines SET mapped_total=999 WHERE id=:lid",
        "DELETE FROM statement_lines WHERE id=:lid",
        "UPDATE financial_statements SET presentation_json=NULL WHERE id=:sid",
        "DELETE FROM financial_statements WHERE id=:sid",
        "INSERT INTO statement_lines(statement_id,line_order,line_label,mapped_total,created_at,updated_at) VALUES(:sid,99,'forged',9,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
    ],
)
def test_raw_sql_rejects_sealed_changes(session, sql):
    _, statement_id, line_id = _built(session)
    before = drill_down(session, line_id)
    with pytest.raises(DBAPIError, match="captured statement"):
        session.execute(text(sql), {"sid": statement_id, "lid": line_id})
        session.commit()
    session.rollback()
    assert drill_down(session, line_id) == before


def test_new_version_and_rollback_still_work(session):
    year_id, _, line_id = _built(session)
    before = drill_down(session, line_id)
    build_statements(session, year_id, statement_types=("BS",))
    session.rollback()
    result = build_statements(session, year_id, statement_types=("BS",))
    session.commit()
    assert result.statements[0].version == 2
    assert drill_down(session, line_id) == before


def test_configured_dialect_rejects_raw_writes():
    """CI migration job runs this against each real migrated database dialect."""
    import os

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    url = os.environ.get("ARAM_GUARD_TEST_URL")
    if not url:
        pytest.skip("explicit migrated dialect database required")
    engine = create_engine(url)
    with engine.connect() as connection:
        outer = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            _, sid, lid = _built(db)
            for sql in (
                "UPDATE statement_lines SET lineage_json=NULL WHERE id=:lid",
                "DELETE FROM statement_lines WHERE id=:lid",
                "UPDATE financial_statements SET presentation_json=NULL WHERE id=:sid",
                "DELETE FROM financial_statements WHERE id=:sid",
                "INSERT INTO statement_lines(statement_id,line_order,line_label,mapped_total,created_at,updated_at) VALUES(:sid,99,'forged',9,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
            ):
                with pytest.raises(DBAPIError, match="captured statement"):
                    with db.begin_nested():
                        db.execute(text(sql), {"sid": sid, "lid": lid})
        outer.rollback()
    engine.dispose()
