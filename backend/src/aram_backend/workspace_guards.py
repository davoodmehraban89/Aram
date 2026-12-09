"""Raw-SQL immutability for additive identity sidecar, both supported dialects."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

TABLES = ("workspace_identities", "workspace_revisions", "workspace_commands")


def names() -> frozenset[str]:
    return (
        frozenset(
            f"aram_immutable_{table}_{op}"
            for table in TABLES
            for op in ("insert", "update", "delete")
        )
        | reuse_names()
    )


def install(conn: Connection) -> None:
    install_reuse_guards(conn)
    existing = set(inspect(conn).get_table_names())
    for table in TABLES:
        if table not in existing:
            continue
        for operation in ("insert", "update", "delete"):
            name = f"aram_immutable_{table}_{operation}"
            condition = (
                "id = NEW.id OR (year_id = NEW.year_id AND kind = NEW.kind AND legacy_id = NEW.legacy_id)"
                if table == "workspace_identities"
                else "year_id = NEW.year_id AND revision = NEW.revision"
            )
            if table == "workspace_commands":
                condition = (
                    "year_id = NEW.year_id AND actor = NEW.actor AND request_key = NEW.request_key"
                )
            predicate = f"EXISTS (SELECT 1 FROM {table} WHERE {condition})"
            when = f" WHEN {predicate}" if operation == "insert" else ""
            pg_if = f"IF {predicate} THEN" if operation == "insert" else ""
            pg_end = "END IF; RETURN NEW;" if operation == "insert" else ""
            if conn.dialect.name == "sqlite":
                conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
                conn.execute(
                    text(
                        f"CREATE TRIGGER {name} BEFORE {operation} ON {table}{when} BEGIN SELECT RAISE(ABORT, 'workspace identity/history is immutable'); END"
                    )
                )
            elif conn.dialect.name == "postgresql":
                conn.execute(
                    text(
                        f"CREATE OR REPLACE FUNCTION {name}() RETURNS trigger AS $$ BEGIN {pg_if} RAISE EXCEPTION 'workspace identity/history is immutable'; {pg_end} END; $$ LANGUAGE plpgsql"
                    )
                )
                conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON {table}"))
                conn.execute(
                    text(
                        f"CREATE TRIGGER {name} BEFORE {operation} ON {table} FOR EACH ROW EXECUTE FUNCTION {name}()"
                    )
                )


LEGACY_KINDS = {"note_definitions": "note", "note_rows": "row", "mapping_rules": "mapping"}


def reuse_names() -> frozenset[str]:
    return frozenset(f"aram_no_identity_reuse_{table}" for table in LEGACY_KINDS)


def install_reuse_guards(conn: Connection) -> None:
    """Reserve captured legacy PKs even after delete, including raw SQL inserts.

    A legacy auto-ID allocation that reuses a retired PK fails explicitly rather
    than inheriting its UUID. Stage2 editor allocates new opaque identities.
    """
    existing = set(inspect(conn).get_table_names())
    if "workspace_identities" not in existing:
        return
    for table, kind in LEGACY_KINDS.items():
        if table not in existing:
            continue
        name = f"aram_no_identity_reuse_{table}"
        condition = f"EXISTS (SELECT 1 FROM workspace_identities WHERE kind = '{kind}' AND legacy_id = NEW.id)"
        message = "captured legacy identity cannot be reused; allocate a new ID"
        if conn.dialect.name == "sqlite":
            conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
            conn.execute(
                text(
                    f"CREATE TRIGGER {name} AFTER INSERT ON {table} WHEN {condition} BEGIN SELECT RAISE(ABORT, '{message}'); END"
                )
            )
        elif conn.dialect.name == "postgresql":
            conn.execute(
                text(
                    f"CREATE OR REPLACE FUNCTION {name}() RETURNS trigger AS $$ BEGIN IF {condition} THEN RAISE EXCEPTION '{message}'; END IF; RETURN NEW; END; $$ LANGUAGE plpgsql"
                )
            )
            conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON {table}"))
            conn.execute(
                text(
                    f"CREATE TRIGGER {name} AFTER INSERT ON {table} FOR EACH ROW EXECUTE FUNCTION {name}()"
                )
            )
