"""Dialect-specific DB triggers for locked-year immutability and audit (D-07).

These run inside the database so raw SQL cannot bypass them (P-08). They are
installed idempotently (DROP IF EXISTS + CREATE) and work on SQLite and
PostgreSQL. The application-level guards in ``database.py`` remain as a first
line; these are the database-level guarantee.
"""

from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection, Engine

# Year-owned tables and how to resolve their owning fiscal-year id from a row.
# ``alias`` is the row reference in the trigger body.
_YEAR_TABLES: dict[str, str] = {
    "ledger_balances": "{alias}.year_id",
    "account_versions": "{alias}.year_id",
    "note_definitions": "{alias}.year_id",
    "mapping_rules": "{alias}.year_id",
    "manual_inputs": "{alias}.year_id",
    "financial_statements": "{alias}.year_id",
    "source_documents": "{alias}.year_id",
    "mapping_source_versions": "{alias}.year_id",
    "mapping_source_entries": "{alias}.year_id",
    "mapping_source_previews": "{alias}.year_id",
    "mapping_source_receipts": "{alias}.year_id",
    "ledger_source_versions": "{alias}.year_id",
    "ledger_source_previews": "{alias}.year_id",
    "ledger_source_receipts": "{alias}.year_id",
    "ledger_balance_transfers": "{alias}.year_id",
    "note_rows": ("(SELECT nd.year_id FROM note_definitions nd WHERE nd.id = {alias}.note_id)"),
    "statement_lines": (
        "(SELECT fs.year_id FROM financial_statements fs WHERE fs.id = {alias}.statement_id)"
    ),
}


def _locked_check_sqlite(table: str, alias: str) -> str:
    year_expr = _YEAR_TABLES[table].format(alias=alias)
    return (
        f"SELECT RAISE(ABORT, 'fiscal year is locked; row is immutable') "
        f"WHERE (SELECT status FROM fiscal_years WHERE id = {year_expr}) = 'LOCKED'"
    )


def _install_ledger_source_immutability(conn: Connection) -> None:
    """Keep confirmed ledger versions and receipts append-only even in Draft."""
    existing = set(inspect(conn).get_table_names())
    for table in ("ledger_source_versions", "ledger_source_receipts"):
        if table not in existing:
            continue
        for operation in ("UPDATE", "DELETE"):
            name = f"aram_immutable_{table}_{operation.lower()}"
            if conn.dialect.name == "sqlite":
                conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
                conn.execute(
                    text(
                        f"CREATE TRIGGER {name} BEFORE {operation} ON {table} "
                        "BEGIN SELECT RAISE(ABORT, 'ledger source records are immutable'); END"
                    )
                )
            elif conn.dialect.name == "postgresql":
                function = f"{name}_fn"
                conn.execute(
                    text(
                        f"CREATE OR REPLACE FUNCTION {function}() RETURNS trigger AS $ledger$ "
                        "BEGIN RAISE EXCEPTION 'ledger source records are immutable'; END; "
                        "$ledger$ LANGUAGE plpgsql"
                    )
                )
                conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON {table}"))
                conn.execute(
                    text(
                        f"CREATE TRIGGER {name} BEFORE {operation} ON {table} "
                        f"FOR EACH ROW EXECUTE FUNCTION {function}()"
                    )
                )


def _install_ledger_source_truncate_guards(conn: Connection) -> None:
    """PostgreSQL TRUNCATE bypasses row-level DELETE triggers."""
    if conn.dialect.name != "postgresql":
        return
    existing = set(inspect(conn).get_table_names())
    for table in (
        "ledger_source_versions", "ledger_source_receipts", "ledger_source_previews"
    ):
        if table not in existing:
            continue
        name = f"aram_immutable_{table}_truncate"
        function = f"{name}_fn"
        conn.execute(
            text(
                f"CREATE OR REPLACE FUNCTION {function}() RETURNS trigger AS $ledger$ "
                "BEGIN RAISE EXCEPTION 'ledger source records are immutable'; END; "
                "$ledger$ LANGUAGE plpgsql"
            )
        )
        conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON {table}"))
        conn.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE TRUNCATE ON {table} "
                f"FOR EACH STATEMENT EXECUTE FUNCTION {function}()"
            )
        )


def _install_ledger_source_replace_guards(conn: Connection) -> None:
    """SQLite REPLACE can bypass DELETE triggers when recursive_triggers is off."""
    if conn.dialect.name != "sqlite":
        return
    existing = set(inspect(conn).get_table_names())
    conflicts = {
        "ledger_source_versions": (
            "id = NEW.id OR (year_id = NEW.year_id AND version = NEW.version)"
        ),
        "ledger_source_receipts": (
            "id = NEW.id OR (year_id = NEW.year_id AND request_key = NEW.request_key) "
            "OR preview_id = NEW.preview_id "
            "OR ledger_source_version_id = NEW.ledger_source_version_id"
        ),
        "ledger_source_previews": "preview_id = NEW.preview_id",
    }
    for table, conflict in conflicts.items():
        if table not in existing:
            continue
        name = f"aram_immutable_{table}_insert"
        message = (
            "ledger source preview is immutable except confirmation"
            if table == "ledger_source_previews"
            else "ledger source records are immutable"
        )
        conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
        conn.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE INSERT ON {table} "
                f"WHEN EXISTS (SELECT 1 FROM {table} WHERE {conflict}) "
                f"BEGIN SELECT RAISE(ABORT, '{message}'); END"
            )
        )


def _install_ledger_preview_confirmation_guard(conn: Connection) -> None:
    """Allow only the one-time confirmation marker to change on a saved preview."""
    if "ledger_source_previews" not in set(inspect(conn).get_table_names()):
        return
    name = "aram_immutable_ledger_source_previews_update"
    if conn.dialect.name == "sqlite":
        conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
        conn.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE UPDATE ON ledger_source_previews "
                "WHEN NOT ("
                "OLD.confirmed_version_id IS NULL "
                "AND NEW.confirmed_version_id IS NOT NULL "
                "AND NEW.preview_id IS OLD.preview_id "
                "AND NEW.year_id IS OLD.year_id "
                "AND NEW.user_id IS OLD.user_id "
                "AND NEW.mapping_version_id IS OLD.mapping_version_id "
                "AND NEW.file_hash IS OLD.file_hash "
                "AND NEW.filename IS OLD.filename "
                "AND NEW.preview_json IS OLD.preview_json "
                "AND NEW.expires_at IS OLD.expires_at "
                "AND NEW.created_at IS OLD.created_at"
                ") BEGIN SELECT RAISE(ABORT, 'ledger source preview is immutable except confirmation'); END"
            )
        )
    elif conn.dialect.name == "postgresql":
        function = f"{name}_fn"
        conn.execute(
            text(
                f"CREATE OR REPLACE FUNCTION {function}() RETURNS trigger AS $ledger$ "
                "BEGIN "
                "IF NOT ("
                "OLD.confirmed_version_id IS NULL "
                "AND NEW.confirmed_version_id IS NOT NULL "
                "AND NEW.preview_id IS NOT DISTINCT FROM OLD.preview_id "
                "AND NEW.year_id IS NOT DISTINCT FROM OLD.year_id "
                "AND NEW.user_id IS NOT DISTINCT FROM OLD.user_id "
                "AND NEW.mapping_version_id IS NOT DISTINCT FROM OLD.mapping_version_id "
                "AND NEW.file_hash IS NOT DISTINCT FROM OLD.file_hash "
                "AND NEW.filename IS NOT DISTINCT FROM OLD.filename "
                "AND NEW.preview_json::text IS NOT DISTINCT FROM OLD.preview_json::text "
                "AND NEW.expires_at IS NOT DISTINCT FROM OLD.expires_at "
                "AND NEW.created_at IS NOT DISTINCT FROM OLD.created_at"
                ") THEN RAISE EXCEPTION 'ledger source preview is immutable except confirmation'; "
                "END IF; RETURN NEW; END; $ledger$ LANGUAGE plpgsql"
            )
        )
        conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON ledger_source_previews"))
        conn.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE UPDATE ON ledger_source_previews "
                f"FOR EACH ROW EXECUTE FUNCTION {function}()"
            )
        )


def _install_ledger_transfer_validation(conn: Connection) -> None:
    """Enforce same-year/same-mapping two-sided transfer and free-balance rules."""
    if "ledger_balance_transfers" not in set(inspect(conn).get_table_names()):
        return
    name = "aram_validate_ledger_balance_transfers_insert"
    predicate = (
        "EXISTS ("
        "SELECT 1 FROM fiscal_years fy "
        "JOIN ledger_source_versions sv ON sv.id = NEW.ledger_source_version_id "
        "JOIN ledger_balances lb ON lb.id = NEW.ledger_balance_id "
        "JOIN mapping_source_entries origin ON origin.id = NEW.origin_mapping_entry_id "
        "JOIN mapping_source_entries dest ON dest.id = NEW.destination_mapping_entry_id "
        "WHERE fy.id = NEW.year_id AND fy.status = 'DRAFT' "
        "AND sv.year_id = NEW.year_id "
        "AND lb.year_id = NEW.year_id AND lb.ledger_source_version_id = sv.id "
        "AND lb.mapping_status = 'matched' "
        "AND lb.mapping_source_entry_id = origin.id "
        "AND origin.year_id = NEW.year_id AND origin.mapping_version_id = sv.mapping_version_id "
        "AND trim(origin.account_code) <> '' AND trim(origin.note_number) <> '' "
        "AND origin.account_code NOT LIKE '#%' AND origin.note_number NOT LIKE '#%' "
        "AND dest.year_id = NEW.year_id AND dest.mapping_version_id = sv.mapping_version_id "
        "AND trim(dest.account_code) <> '' AND trim(dest.note_number) <> '' "
        "AND dest.account_code NOT LIKE '#%' AND dest.note_number NOT LIKE '#%' "
        "AND (trim(dest.subnote_title) = '' OR dest.subnote_title NOT LIKE '#%') "
        "AND trim(NEW.request_key) <> '' AND trim(NEW.reason) <> '' AND trim(NEW.evidence) <> '' "
        "AND NEW.origin_delta_rial = CASE WHEN lb.closing > 0 "
        "THEN -NEW.amount_rial ELSE NEW.amount_rial END "
        "AND NEW.destination_delta_rial = -NEW.origin_delta_rial "
        "AND NEW.amount_rial = CAST(NEW.amount_rial AS BIGINT) "
        "AND NEW.origin_delta_rial = CAST(NEW.origin_delta_rial AS BIGINT) "
        "AND NEW.destination_delta_rial = CAST(NEW.destination_delta_rial AS BIGINT) "
        "AND lb.closing <> 0 "
        "AND CASE WHEN lb.closing < 0 THEN "
        "lb.closing + COALESCE(("
        "SELECT SUM(prior.origin_delta_rial) FROM ledger_balance_transfers prior "
        "WHERE prior.year_id = NEW.year_id AND prior.ledger_balance_id = lb.id"
        "), 0) + NEW.origin_delta_rial <= 0 "
        "ELSE "
        "lb.closing + COALESCE(("
        "SELECT SUM(prior.origin_delta_rial) FROM ledger_balance_transfers prior "
        "WHERE prior.year_id = NEW.year_id AND prior.ledger_balance_id = lb.id"
        "), 0) + NEW.origin_delta_rial >= 0 END"
        ")"
    )
    if conn.dialect.name == "sqlite":
        conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
        conn.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE INSERT ON ledger_balance_transfers "
                f"WHEN NOT {predicate} "
                "BEGIN SELECT RAISE(ABORT, 'partial transfer scope or free balance is invalid'); END"
            )
        )
    elif conn.dialect.name == "postgresql":
        function = f"{name}_fn"
        conn.execute(
            text(
                f"CREATE OR REPLACE FUNCTION {function}() RETURNS trigger AS $transfer$ "
                f"BEGIN IF NOT {predicate} THEN "
                "RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'partial transfer scope or free balance is invalid'; "
                "END IF; RETURN NEW; END; $transfer$ LANGUAGE plpgsql"
            )
        )
        conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON ledger_balance_transfers"))
        conn.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE INSERT ON ledger_balance_transfers "
                f"FOR EACH ROW EXECUTE FUNCTION {function}()"
            )
        )


def _install_ledger_transfer_immutability(conn: Connection) -> None:
    """Transfers are append-only; their original source and audit legs never change."""
    if "ledger_balance_transfers" not in set(inspect(conn).get_table_names()):
        return
    for operation in ("UPDATE", "DELETE"):
        name = f"aram_immutable_ledger_balance_transfers_{operation.lower()}"
        if conn.dialect.name == "sqlite":
            conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
            conn.execute(
                text(
                    f"CREATE TRIGGER {name} BEFORE {operation} ON ledger_balance_transfers "
                    "BEGIN SELECT RAISE(ABORT, 'partial transfer history is immutable'); END"
                )
            )
        elif conn.dialect.name == "postgresql":
            function = f"{name}_fn"
            conn.execute(
                text(
                    f"CREATE OR REPLACE FUNCTION {function}() RETURNS trigger AS $transfer$ "
                    "BEGIN RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'partial transfer history is immutable'; "
                    "END; $transfer$ LANGUAGE plpgsql"
                )
            )
            conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON ledger_balance_transfers"))
            conn.execute(
                text(
                    f"CREATE TRIGGER {name} BEFORE {operation} ON ledger_balance_transfers "
                    f"FOR EACH ROW EXECUTE FUNCTION {function}()"
                )
            )


def _install_ledger_transfer_replace_guard(conn: Connection) -> None:
    """SQLite REPLACE must not overwrite an existing immutable transfer receipt."""
    if (
        conn.dialect.name != "sqlite"
        or "ledger_balance_transfers" not in set(inspect(conn).get_table_names())
    ):
        return
    name = "aram_immutable_ledger_balance_transfers_insert"
    conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
    conn.execute(
        text(
            f"CREATE TRIGGER {name} BEFORE INSERT ON ledger_balance_transfers "
            "WHEN EXISTS (SELECT 1 FROM ledger_balance_transfers "
            "WHERE id = NEW.id OR (year_id = NEW.year_id AND request_key = NEW.request_key)) "
            "BEGIN SELECT RAISE(ABORT, 'partial transfer history is immutable'); END"
        )
    )


def _install_ledger_transfer_truncate_guard(conn: Connection) -> None:
    """PostgreSQL TRUNCATE bypasses row-level DELETE triggers."""
    if (
        conn.dialect.name != "postgresql"
        or "ledger_balance_transfers" not in set(inspect(conn).get_table_names())
    ):
        return
    name = "aram_immutable_ledger_balance_transfers_truncate"
    function = f"{name}_fn"
    conn.execute(
        text(
            f"CREATE OR REPLACE FUNCTION {function}() RETURNS trigger AS $transfer$ "
            "BEGIN RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'partial transfer history is immutable'; "
            "END; $transfer$ LANGUAGE plpgsql"
        )
    )
    conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON ledger_balance_transfers"))
    conn.execute(
        text(
            f"CREATE TRIGGER {name} BEFORE TRUNCATE ON ledger_balance_transfers "
            f"FOR EACH STATEMENT EXECUTE FUNCTION {function}()"
        )
    )


def install_triggers(conn: Connection) -> None:
    """Install immutability + audit triggers (idempotent).

    Only tables that currently exist are guarded, so this stays safe when called
    during a downgrade after a year-owned table has already been dropped.
    """
    existing = set(inspect(conn).get_table_names())
    tables = {t: expr for t, expr in _YEAR_TABLES.items() if t in existing}
    dialect = conn.dialect.name
    if dialect == "sqlite":
        _install_sqlite(conn, tables)
    elif dialect == "postgresql":
        _install_postgresql(conn, tables)
    if dialect in {"sqlite", "postgresql"}:
        _install_snapshot_guards(conn)
        from aram_backend.workspace_guards import install

        install(conn)
        from aram_backend.workspace_fence import install as install_fence

        install_fence(conn)
        _install_ledger_source_immutability(conn)
        _install_ledger_source_replace_guards(conn)
        _install_ledger_source_truncate_guards(conn)
        _install_ledger_preview_confirmation_guard(conn)
        _install_ledger_transfer_validation(conn)
        _install_ledger_transfer_immutability(conn)
        _install_ledger_transfer_replace_guard(conn)
        _install_ledger_transfer_truncate_guard(conn)
        from aram_backend.approval_guard import install as install_approval

        install_approval(conn, tables)


def _snapshot_tables(conn: Connection) -> dict[str, str]:
    inspector = inspect(conn)
    return {
        table: column
        for table, column in {
            "statement_lines": "lineage_json",
            "financial_statements": "presentation_json",
        }.items()
        if table in inspector.get_table_names()
        and column in {c["name"] for c in inspector.get_columns(table)}
    }


def _install_snapshot_guards(conn: Connection) -> None:
    for table, column in _snapshot_tables(conn).items():
        for op in ("UPDATE", "DELETE"):
            name = f"aram_snapshot_{table}_{op.lower()}"
            condition = f"OLD.{column} IS NOT NULL AND CAST(OLD.{column} AS TEXT) <> 'null'"
            if conn.dialect.name == "sqlite":
                conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
                conn.execute(
                    text(
                        f"CREATE TRIGGER {name} BEFORE {op} ON {table} WHEN {condition} BEGIN SELECT RAISE(ABORT, 'captured statement is immutable'); END"
                    )
                )
            else:
                conn.execute(
                    text(
                        f"CREATE OR REPLACE FUNCTION {name}() RETURNS trigger AS $$ BEGIN IF {condition} THEN RAISE EXCEPTION 'captured statement is immutable'; END IF; IF TG_OP = 'DELETE' THEN RETURN OLD; END IF; RETURN NEW; END; $$ LANGUAGE plpgsql"
                    )
                )
                conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON {table}"))
                conn.execute(
                    text(
                        f"CREATE TRIGGER {name} BEFORE {op} ON {table} FOR EACH ROW EXECUTE FUNCTION {name}()"
                    )
                )
    if len(_snapshot_tables(conn)) == 2:
        condition = "EXISTS (SELECT 1 FROM financial_statements WHERE id=NEW.statement_id AND presentation_json IS NOT NULL AND CAST(presentation_json AS TEXT) <> 'null')"
        name = "aram_snapshot_line_insert"
        if conn.dialect.name == "sqlite":
            conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
            conn.execute(
                text(
                    f"CREATE TRIGGER {name} BEFORE INSERT ON statement_lines WHEN {condition} BEGIN SELECT RAISE(ABORT, 'captured statement is immutable'); END"
                )
            )
        else:
            conn.execute(
                text(
                    f"CREATE OR REPLACE FUNCTION {name}() RETURNS trigger AS $$ BEGIN IF {condition} THEN RAISE EXCEPTION 'captured statement is immutable'; END IF; RETURN NEW; END; $$ LANGUAGE plpgsql"
                )
            )
            conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON statement_lines"))
            conn.execute(
                text(
                    f"CREATE TRIGGER {name} BEFORE INSERT ON statement_lines FOR EACH ROW EXECUTE FUNCTION {name}()"
                )
            )


def _install_sqlite(conn: Connection, tables: dict[str, str]) -> None:
    for table in tables:
        for op, alias in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
            name = f"aram_lock_{table}_{op.lower()}"
            conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
            check = _locked_check_sqlite(table, alias)
            conn.execute(text(f"CREATE TRIGGER {name} BEFORE {op} ON {table} BEGIN {check}; END"))
    # Audit log is append-only.
    for op in ("UPDATE", "DELETE"):
        name = f"aram_audit_{op.lower()}"
        conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
        conn.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE {op} ON audit_entries "
                f"BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END"
            )
        )
    _install_lifecycle_sqlite(conn)


def _install_lifecycle_sqlite(conn: Connection) -> None:
    conn.execute(text("DROP TRIGGER IF EXISTS aram_fiscal_year_transition"))
    conn.execute(
        text(
            """
            CREATE TRIGGER aram_fiscal_year_transition
            BEFORE UPDATE OF status ON fiscal_years
            BEGIN
                SELECT RAISE(ABORT, 'invalid fiscal-year transition')
                WHERE NOT (
                    (OLD.status = 'DRAFT' AND NEW.status = 'APPROVED')
                    OR (OLD.status = 'APPROVED' AND NEW.status = 'LOCKED')
                    OR (OLD.status = 'LOCKED' AND NEW.status = 'APPROVED'
                        AND EXISTS (SELECT 1 FROM reopen_requests
                                    WHERE year_id = OLD.id AND status = 'approved'))
                );
            END
            """
        )
    )
    conn.execute(text("DROP TRIGGER IF EXISTS aram_fiscal_year_no_delete"))
    conn.execute(
        text(
            """
            CREATE TRIGGER aram_fiscal_year_no_delete
            BEFORE DELETE ON fiscal_years
            BEGIN
                SELECT RAISE(ABORT, 'approved or locked fiscal year cannot be deleted')
                WHERE OLD.status IN ('APPROVED', 'LOCKED');
            END
            """
        )
    )


def _install_postgresql(conn: Connection, tables: dict[str, str]) -> None:
    conn.execute(
        text(
            """
            CREATE OR REPLACE FUNCTION aram_guard_locked() RETURNS trigger AS $$
            DECLARE yid integer; ystatus varchar;
            BEGIN
                IF TG_TABLE_NAME = 'note_rows' THEN
                    SELECT year_id INTO yid FROM note_definitions WHERE id = NEW.note_id;
                ELSIF TG_TABLE_NAME = 'statement_lines' THEN
                    SELECT year_id INTO yid FROM financial_statements WHERE id = NEW.statement_id;
                ELSE
                    yid := NEW.year_id;
                END IF;
                SELECT status INTO ystatus FROM fiscal_years WHERE id = yid;
                IF ystatus = 'LOCKED' THEN
                    RAISE EXCEPTION 'fiscal year is locked; row is immutable';
                END IF;
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql
            """
        )
    )
    for table in tables:
        # DELETE uses OLD; route via a separate function for OLD reference.
        for op in ("INSERT", "UPDATE"):
            name = f"aram_lock_{table}_{op.lower()}"
            conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON {table}"))
            conn.execute(
                text(
                    f"CREATE TRIGGER {name} BEFORE {op} ON {table} "
                    f"FOR EACH ROW EXECUTE FUNCTION aram_guard_locked()"
                )
            )
    conn.execute(
        text(
            """
            CREATE OR REPLACE FUNCTION aram_guard_locked_delete() RETURNS trigger AS $$
            DECLARE yid integer; ystatus varchar;
            BEGIN
                IF TG_TABLE_NAME = 'note_rows' THEN
                    SELECT year_id INTO yid FROM note_definitions WHERE id = OLD.note_id;
                ELSIF TG_TABLE_NAME = 'statement_lines' THEN
                    SELECT year_id INTO yid FROM financial_statements WHERE id = OLD.statement_id;
                ELSE
                    yid := OLD.year_id;
                END IF;
                SELECT status INTO ystatus FROM fiscal_years WHERE id = yid;
                IF ystatus = 'LOCKED' THEN
                    RAISE EXCEPTION 'fiscal year is locked; row is immutable';
                END IF;
                RETURN OLD;
            END;
            $$ LANGUAGE plpgsql
            """
        )
    )
    for table in tables:
        name = f"aram_lock_{table}_delete"
        conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON {table}"))
        conn.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE DELETE ON {table} "
                f"FOR EACH ROW EXECUTE FUNCTION aram_guard_locked_delete()"
            )
        )
    conn.execute(
        text(
            """
            CREATE OR REPLACE FUNCTION aram_audit_append_only() RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'audit log is append-only';
            END;
            $$ LANGUAGE plpgsql
            """
        )
    )
    for op in ("UPDATE", "DELETE"):
        name = f"aram_audit_{op.lower()}"
        conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON audit_entries"))
        conn.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE {op} ON audit_entries "
                f"FOR EACH ROW EXECUTE FUNCTION aram_audit_append_only()"
            )
        )
    _install_lifecycle_postgresql(conn)


def _install_lifecycle_postgresql(conn: Connection) -> None:
    conn.execute(
        text(
            """
            CREATE OR REPLACE FUNCTION aram_fiscal_year_transition() RETURNS trigger AS $$
            BEGIN
                IF NOT (
                    (OLD.status = 'DRAFT' AND NEW.status = 'APPROVED')
                    OR (OLD.status = 'APPROVED' AND NEW.status = 'LOCKED')
                    OR (OLD.status = 'LOCKED' AND NEW.status = 'APPROVED'
                        AND EXISTS (SELECT 1 FROM reopen_requests
                                    WHERE year_id = OLD.id AND status = 'approved'))
                ) THEN
                    RAISE EXCEPTION 'invalid fiscal-year transition';
                END IF;
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql
            """
        )
    )
    conn.execute(text("DROP TRIGGER IF EXISTS aram_fiscal_year_transition ON fiscal_years"))
    conn.execute(
        text(
            "CREATE TRIGGER aram_fiscal_year_transition BEFORE UPDATE OF status "
            "ON fiscal_years FOR EACH ROW EXECUTE FUNCTION aram_fiscal_year_transition()"
        )
    )
    conn.execute(
        text(
            """
            CREATE OR REPLACE FUNCTION aram_fiscal_year_no_delete() RETURNS trigger AS $$
            BEGIN
                IF OLD.status IN ('APPROVED', 'LOCKED') THEN
                    RAISE EXCEPTION 'approved or locked fiscal year cannot be deleted';
                END IF;
                RETURN OLD;
            END;
            $$ LANGUAGE plpgsql
            """
        )
    )
    conn.execute(text("DROP TRIGGER IF EXISTS aram_fiscal_year_no_delete ON fiscal_years"))
    conn.execute(
        text(
            "CREATE TRIGGER aram_fiscal_year_no_delete BEFORE DELETE ON fiscal_years "
            "FOR EACH ROW EXECUTE FUNCTION aram_fiscal_year_no_delete()"
        )
    )


def install_on_engine(engine: Engine) -> None:
    with engine.begin() as conn:
        install_triggers(conn)


def expected_trigger_names(dialect: str | None = None) -> frozenset[str]:
    """The full D-07 trigger set, identical on SQLite and PostgreSQL (R4).

    Used by the post-migration trigger check: a restored or upgraded database
    must carry every one of these before it is served (booklet 2.1 R4).
    """
    names = {
        f"aram_lock_{table}_{op}" for table in _YEAR_TABLES for op in ("insert", "update", "delete")
    }
    names |= {
        f"aram_immutable_{table}_{op}"
        for table in ("ledger_source_versions", "ledger_source_receipts")
        for op in ("update", "delete")
    }
    names.add("aram_immutable_ledger_source_previews_update")
    names.add("aram_validate_ledger_balance_transfers_insert")
    names |= {
        f"aram_immutable_ledger_balance_transfers_{operation}"
        for operation in ("update", "delete")
    }
    if dialect == "postgresql":
        names.add("aram_immutable_ledger_balance_transfers_truncate")
        names |= {
            f"aram_immutable_{table}_truncate"
            for table in (
                "ledger_source_versions", "ledger_source_receipts", "ledger_source_previews"
            )
        }
    if dialect != "postgresql":
        names.add("aram_immutable_ledger_balance_transfers_insert")
        names |= {
            f"aram_immutable_{table}_insert"
            for table in (
                "ledger_source_versions", "ledger_source_receipts", "ledger_source_previews"
            )
        }
    names |= {
        "aram_audit_update",
        "aram_audit_delete",
        "aram_fiscal_year_transition",
        "aram_fiscal_year_no_delete",
    }
    names |= {
        f"aram_snapshot_{table}_{op}"
        for table in ("statement_lines", "financial_statements")
        for op in ("update", "delete")
    }
    names.add("aram_snapshot_line_insert")
    from aram_backend.approval_guard import names as approval_names
    from aram_backend.workspace_fence import names as fence_names
    from aram_backend.workspace_guards import names as workspace_names

    return (
        frozenset(names) | workspace_names() | fence_names(dialect) | approval_names(_YEAR_TABLES)
    )


def installed_trigger_names(engine: Engine) -> frozenset[str]:
    """Trigger names actually present in the database, per dialect (R4)."""
    with engine.connect() as conn:
        if conn.dialect.name == "sqlite":
            rows = conn.execute(text("SELECT name FROM sqlite_master WHERE type='trigger'")).all()
        else:
            rows = conn.execute(text("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal")).all()
    return frozenset(row[0] for row in rows)


__all__ = [
    "install_triggers",
    "install_on_engine",
    "expected_trigger_names",
    "installed_trigger_names",
]
