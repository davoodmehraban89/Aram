"""Shared approval/input write barrier. Static identifiers only; no source DB access."""

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

PROTECTED_MESSAGE = "fiscal year is approved or locked; row is immutable"


def lock_approval_inputs(session: Session, year_id: int) -> None:
    # UPDATE, not a snapshot-only SELECT: SQLite reserves its writer before
    # controls; PostgreSQL writers share this row version. Higher isolation
    # fails with serialization failure rather than approving an old snapshot.
    # Do not touch timestamps, status, identity or financial source values.
    with session.no_autoflush:
        session.execute(
            text("UPDATE fiscal_years SET id = id WHERE id = :year_id"), {"year_id": year_id}
        )


def names(tables: dict[str, str]) -> frozenset[str]:
    return frozenset(
        f"aram_approval_{table}_{op}" for table in tables for op in ("insert", "update", "delete")
    )


def install(connection: Connection, tables: dict[str, str]) -> None:
    for table, owner in tables.items():
        for op in ("insert", "update", "delete"):
            name = f"aram_approval_{table}_{op}"
            aliases = ("OLD", "NEW") if op == "update" else ("OLD",) if op == "delete" else ("NEW",)
            years = [owner.format(alias=alias) for alias in aliases]
            if connection.dialect.name == "sqlite":
                connection.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
                condition = " OR ".join(
                    f"EXISTS (SELECT 1 FROM fiscal_years WHERE id = {year} AND status IN ('APPROVED', 'LOCKED'))"
                    for year in years
                )
                connection.execute(
                    text(
                        f"CREATE TRIGGER {name} BEFORE {op.upper()} ON {table} BEGIN SELECT RAISE(ABORT, '{PROTECTED_MESSAGE}') WHERE {condition}; END"
                    )
                )
            elif connection.dialect.name == "postgresql":
                # Sorted old/new ownership prevents moving a row out of a
                # protected period and gives cross-year writers one lock order.
                year_list = ", ".join(years)
                returned = "OLD" if op == "delete" else "NEW"
                connection.execute(
                    text(f"""
                    CREATE OR REPLACE FUNCTION {name}() RETURNS trigger AS $$
                    DECLARE yid integer; ystatus varchar;
                    BEGIN
                        FOR yid IN SELECT id FROM fiscal_years WHERE id IN ({year_list}) ORDER BY id LOOP
                            UPDATE fiscal_years SET id = id WHERE id = yid RETURNING status INTO ystatus;
                            IF ystatus IN ('APPROVED', 'LOCKED') THEN
                                RAISE EXCEPTION '{PROTECTED_MESSAGE}';
                            END IF;
                        END LOOP;
                        RETURN {returned};
                    END; $$ LANGUAGE plpgsql
                """)
                )
                connection.execute(text(f"DROP TRIGGER IF EXISTS {name} ON {table}"))
                connection.execute(
                    text(
                        f"CREATE TRIGGER {name} BEFORE {op.upper()} ON {table} FOR EACH ROW EXECUTE FUNCTION {name}()"
                    )
                )
