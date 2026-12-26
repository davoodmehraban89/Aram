"""Opt-in DB legacy-write refusal. No HTTP route or financial runtime cutover.

All identifiers below are static schema identifiers, never request input. DDL
privileges remain trusted: a database owner can drop triggers, as with D-07.
"""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

MESSAGE = "workspace legacy writes sealed; use versioned editor"
# Explicit inventory: adding a financial source table requires extending this.
OWNERS = {
    "account_versions": "{a}.year_id",
    "ledger_balances": "{a}.year_id",
    "note_definitions": "{a}.year_id",
    "mapping_rules": "{a}.year_id",
    "manual_inputs": "{a}.year_id",
    "financial_statements": "{a}.year_id",
    "source_documents": "{a}.year_id",
    "mapping_source_versions": "{a}.year_id",
    "mapping_source_entries": "{a}.year_id",
    "mapping_source_previews": "{a}.year_id",
    "mapping_source_receipts": "{a}.year_id",
    "ledger_source_versions": "{a}.year_id",
    "ledger_source_previews": "{a}.year_id",
    "ledger_source_receipts": "{a}.year_id",
    "reopen_requests": "{a}.year_id",
    "fiscal_years": "{a}.id",
    "note_rows": "(SELECT year_id FROM note_definitions WHERE id = {a}.note_id)",
    "statement_lines": "(SELECT year_id FROM financial_statements WHERE id = {a}.statement_id)",
}
TABLES = (*OWNERS, "companies", "source_files")
OPS = ("insert", "update", "delete")


def names(dialect: str | None = None) -> frozenset[str]:
    extra = (
        [
            f"aram_fence_{t}_truncate"
            for t in (*TABLES, "workspace_seals", "workspace_writer_barrier")
        ]
        if dialect == "postgresql"
        else []
    )
    return frozenset(
        extra
        + [f"aram_fence_{t}_{op}" for t in TABLES for op in OPS]
        + [f"aram_fence_workspace_seals_{op}" for op in OPS]
        + [f"aram_fence_workspace_writer_barrier_{op}" for op in OPS]
    )


def _sealed(
    table: str, alias: str, existing: set[str], existing_columns: dict[str, set[str]]
) -> str:
    if table in OWNERS:
        owner = OWNERS[table].format(a=alias)
        predicate = f"EXISTS (SELECT 1 FROM workspace_seals WHERE year_id = {owner})"
        if table in {"mapping_rules", "statement_lines"}:
            predicate += (
                " OR EXISTS (SELECT 1 FROM workspace_seals s JOIN note_definitions n "
                f"ON n.year_id = s.year_id WHERE n.id = {alias}.target_note_id)"
            )
        if table == "ledger_balances":
            if "source_documents" in existing:
                predicate += (
                    f" OR EXISTS (SELECT 1 FROM source_documents d WHERE d.id = {alias}.source_document_id "
                    f"AND d.year_id <> {alias}.year_id)"
                    " OR EXISTS (SELECT 1 FROM workspace_seals s JOIN source_documents d "
                    f"ON d.year_id = s.year_id WHERE d.id = {alias}.source_document_id)"
                )
            if (
                "ledger_source_versions" in existing
                and "ledger_source_version_id" in existing_columns.get("ledger_balances", set())
            ):
                predicate += (
                    f" OR EXISTS (SELECT 1 FROM ledger_source_versions v WHERE v.id = {alias}.ledger_source_version_id "
                    f"AND v.year_id <> {alias}.year_id)"
                    " OR EXISTS (SELECT 1 FROM workspace_seals s JOIN ledger_source_versions v "
                    f"ON v.year_id = s.year_id WHERE v.id = {alias}.ledger_source_version_id)"
                )
            if (
                {"mapping_source_entries", "mapping_source_versions"} <= existing
                and "mapping_source_entry_id" in existing_columns.get("ledger_balances", set())
            ):
                predicate += (
                    f" OR EXISTS (SELECT 1 FROM mapping_source_entries e JOIN mapping_source_versions m "
                    f"ON m.id = e.mapping_version_id WHERE e.id = {alias}.mapping_source_entry_id "
                    f"AND m.year_id <> {alias}.year_id)"
                )
        if table == "ledger_source_versions":
            if "source_documents" in existing:
                predicate += (
                    f" OR EXISTS (SELECT 1 FROM source_documents d WHERE d.id = {alias}.source_document_id "
                    f"AND d.year_id <> {alias}.year_id)"
                    " OR EXISTS (SELECT 1 FROM workspace_seals s JOIN source_documents d "
                    f"ON d.year_id = s.year_id WHERE d.id = {alias}.source_document_id)"
                )
            if "mapping_source_versions" in existing:
                predicate += (
                    f" OR EXISTS (SELECT 1 FROM mapping_source_versions m WHERE m.id = {alias}.mapping_version_id "
                    f"AND m.year_id <> {alias}.year_id)"
                    " OR EXISTS (SELECT 1 FROM workspace_seals s JOIN mapping_source_versions m "
                    f"ON m.year_id = s.year_id WHERE m.id = {alias}.mapping_version_id)"
                )
        if table == "ledger_source_previews" and "mapping_source_versions" in existing:
            predicate += (
                f" OR EXISTS (SELECT 1 FROM mapping_source_versions m WHERE m.id = {alias}.mapping_version_id "
                f"AND m.year_id <> {alias}.year_id)"
                " OR EXISTS (SELECT 1 FROM workspace_seals s JOIN mapping_source_versions m "
                f"ON m.year_id = s.year_id WHERE m.id = {alias}.mapping_version_id)"
            )
        if table == "ledger_source_receipts":
            if "ledger_source_previews" in existing:
                predicate += (
                    f" OR EXISTS (SELECT 1 FROM ledger_source_previews p WHERE p.preview_id = {alias}.preview_id "
                    f"AND p.year_id <> {alias}.year_id)"
                    " OR EXISTS (SELECT 1 FROM workspace_seals s JOIN ledger_source_previews p "
                    f"ON p.year_id = s.year_id WHERE p.preview_id = {alias}.preview_id)"
                )
            if "ledger_source_versions" in existing:
                predicate += (
                    f" OR EXISTS (SELECT 1 FROM ledger_source_versions v WHERE v.id = {alias}.ledger_source_version_id "
                    f"AND v.year_id <> {alias}.year_id)"
                    " OR EXISTS (SELECT 1 FROM workspace_seals s JOIN ledger_source_versions v "
                    f"ON v.year_id = s.year_id WHERE v.id = {alias}.ledger_source_version_id)"
                )
        return f"({predicate})"
    if table == "companies":
        return (
            "EXISTS (SELECT 1 FROM workspace_seals s JOIN fiscal_years y "
            f"ON y.id = s.year_id WHERE y.company_id = {alias}.id)"
        )
    return (
        "EXISTS (SELECT 1 FROM workspace_seals s JOIN source_documents d "
        f"ON d.year_id = s.year_id WHERE d.source_file_hash = {alias}.sha256)"
    )


def _predicate(
    table: str, op: str, existing: set[str], existing_columns: dict[str, set[str]]
) -> str:
    aliases = ("OLD", "NEW") if op == "update" else ("OLD",) if op == "delete" else ("NEW",)
    parts = [_sealed(table, a, existing, existing_columns) for a in aliases]
    if op in {"insert", "update"}:
        # SQLite INSERT/UPDATE OR REPLACE does not reliably fire delete triggers. Inspect the
        # incumbent PK too, even when NEW changes ownership to an unsealed year.
        pk = {"source_files": "sha256", "mapping_source_previews": "preview_id", "ledger_source_previews": "preview_id"}.get(table, "id")
        conflicts = f"incumbent.{pk} = NEW.{pk}"
        if table == "companies":
            conflicts += " OR incumbent.code = NEW.code"
        elif table == "fiscal_years":
            conflicts += " OR (incumbent.company_id = NEW.company_id AND incumbent.year = NEW.year)"
        parts.append(
            f"EXISTS (SELECT 1 FROM {table} incumbent WHERE ({conflicts}) "
            f"AND {_sealed(table, 'incumbent', existing, existing_columns)})"
        )
    return " OR ".join(parts)


def install(conn: Connection) -> None:
    inspector = inspect(conn)
    existing = set(inspector.get_table_names())
    existing_columns = {
        table: {column["name"] for column in inspector.get_columns(table)}
        for table in existing
    }
    if not {"workspace_seals", "workspace_writer_barrier"} <= existing:
        return
    if not conn.scalar(text("SELECT COUNT(*) FROM workspace_writer_barrier")):
        conn.execute(text("INSERT INTO workspace_writer_barrier (id, generation) VALUES (1, 0)"))
    for table in TABLES:
        if table not in existing:
            continue
        for op in OPS:
            _trigger(conn, table, op, _predicate(table, op, existing, existing_columns), MESSAGE, barrier=True)
    for op in OPS:
        # Seal insertion invalidates pre-existing REPEATABLE READ snapshots;
        # its validation is the internal service's responsibility.
        _trigger(
            conn,
            "workspace_seals",
            op,
            "EXISTS (SELECT 1 FROM workspace_seals WHERE year_id = NEW.year_id)"
            if op == "insert"
            else "1 = 1",
            "workspace seal is immutable",
            seal_insert=op == "insert",
        )
        condition = (
            "EXISTS (SELECT 1 FROM workspace_writer_barrier WHERE id = NEW.id)"
            if op == "insert"
            else "NEW.id <> OLD.id OR NEW.generation <= OLD.generation"
            if op == "update"
            else "1 = 1"
        )
        _trigger(conn, "workspace_writer_barrier", op, condition, "invalid workspace barrier")
    if conn.dialect.name == "postgresql":
        # TRUNCATE bypasses row triggers, so refuse it conservatively whenever
        # any year is sealed. Fence metadata itself must never be truncated.
        for table in (*TABLES, "workspace_seals", "workspace_writer_barrier"):
            if table not in existing:
                continue
            name = f"aram_fence_{table}_truncate"
            condition = (
                "TRUE"
                if table.startswith("workspace_")
                else "EXISTS (SELECT 1 FROM workspace_seals)"
            )
            conn.execute(
                text(f"""
                CREATE OR REPLACE FUNCTION {name}() RETURNS trigger AS $$ BEGIN
                PERFORM generation FROM workspace_writer_barrier WHERE id = 1 FOR SHARE;
                IF {condition} THEN RAISE EXCEPTION '{MESSAGE}'; END IF;
                RETURN NULL; END; $$ LANGUAGE plpgsql
            """)
            )
            conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON {table}"))
            conn.execute(
                text(
                    f"CREATE TRIGGER {name} BEFORE TRUNCATE ON {table} "
                    f"FOR EACH STATEMENT EXECUTE FUNCTION {name}()"
                )
            )


def _trigger(
    conn: Connection,
    table: str,
    op: str,
    condition: str,
    message: str,
    *,
    barrier: bool = False,
    seal_insert: bool = False,
) -> None:
    name = f"aram_fence_{table}_{op}"
    advance = (
        "UPDATE workspace_writer_barrier SET generation = generation + 1 WHERE id = 1;"
        if seal_insert
        else ""
    )
    if conn.dialect.name == "sqlite":
        conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
        conn.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE {op} ON {table} BEGIN "
                f"SELECT RAISE(ABORT, '{message}') WHERE {condition}; {advance} END"
            )
        )
    elif conn.dialect.name == "postgresql":
        lock = (
            "PERFORM generation FROM workspace_writer_barrier WHERE id = 1 FOR SHARE; "
            "IF NOT FOUND THEN RAISE EXCEPTION 'workspace barrier missing'; END IF;"
            if barrier
            else ""
        )
        conn.execute(
            text(f"""
            CREATE OR REPLACE FUNCTION {name}() RETURNS trigger AS $$ BEGIN
            {lock} IF {condition} THEN RAISE EXCEPTION '{message}'; END IF;
            {advance} IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW; END; $$ LANGUAGE plpgsql
        """)
        )
        conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON {table}"))
        conn.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE {op} ON {table} "
                f"FOR EACH ROW EXECUTE FUNCTION {name}()"
            )
        )
