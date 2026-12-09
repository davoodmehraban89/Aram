"""Serialize year-owned input writes against approval, preserving source values."""

from alembic import op
from sqlalchemy import text

from aram_backend.approval_guard import names
from aram_backend.db_triggers import _YEAR_TABLES, install_triggers

revision = "20261203_20"
down_revision = "20261203_19"
branch_labels = None
depends_on = None


def upgrade() -> None:
    install_triggers(op.get_bind())


def downgrade() -> None:
    conn = op.get_bind()
    if conn.scalar(
        text("SELECT COUNT(*) FROM fiscal_years WHERE status IN ('APPROVED', 'LOCKED')")
    ):
        raise RuntimeError("protected fiscal years exist; restore a verified backup")
    for table in _YEAR_TABLES:
        for name in names({table: _YEAR_TABLES[table]}):
            suffix = f" ON {table}" if conn.dialect.name == "postgresql" else ""
            conn.execute(text(f"DROP TRIGGER IF EXISTS {name}{suffix}"))
            if conn.dialect.name == "postgresql":
                conn.execute(text(f"DROP FUNCTION IF EXISTS {name}()"))
