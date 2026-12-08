"""Seal captured statement evidence, including in Draft years."""

from alembic import op
from sqlalchemy import text

from aram_backend.db_triggers import install_triggers

revision = "20261203_16"
down_revision = "20261203_15"
branch_labels = None
depends_on = None


def upgrade() -> None:
    install_triggers(op.get_bind())


def downgrade() -> None:
    conn = op.get_bind()
    pairs = [
        (table, f"aram_snapshot_{table}_{operation}")
        for table in ("statement_lines", "financial_statements")
        for operation in ("update", "delete")
    ]
    pairs.append(("statement_lines", "aram_snapshot_line_insert"))
    for table, name in pairs:
        suffix = f" ON {table}" if conn.dialect.name == "postgresql" else ""
        conn.execute(text(f"DROP TRIGGER IF EXISTS {name}{suffix}"))
        if conn.dialect.name == "postgresql":
            conn.execute(text(f"DROP FUNCTION IF EXISTS {name}()"))
