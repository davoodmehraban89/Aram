"""Raw-SQL immutability for additive identity sidecar, both supported dialects."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

TABLES = ("workspace_identities", "workspace_revisions")


def names() -> frozenset[str]:
    return frozenset(
        f"aram_immutable_{table}_{op}" for table in TABLES for op in ("update", "delete")
    )


def install(conn: Connection) -> None:
    existing = set(inspect(conn).get_table_names())
    for table in TABLES:
        if table not in existing:
            continue
        for operation in ("update", "delete"):
            name = f"aram_immutable_{table}_{operation}"
            if conn.dialect.name == "sqlite":
                conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
                conn.execute(
                    text(
                        f"CREATE TRIGGER {name} BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT, 'workspace identity/history is immutable'); END"
                    )
                )
            elif conn.dialect.name == "postgresql":
                conn.execute(
                    text(
                        f"CREATE OR REPLACE FUNCTION {name}() RETURNS trigger AS $$ BEGIN RAISE EXCEPTION 'workspace identity/history is immutable'; END; $$ LANGUAGE plpgsql"
                    )
                )
                conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON {table}"))
                conn.execute(
                    text(
                        f"CREATE TRIGGER {name} BEFORE {operation} ON {table} FOR EACH ROW EXECUTE FUNCTION {name}()"
                    )
                )
