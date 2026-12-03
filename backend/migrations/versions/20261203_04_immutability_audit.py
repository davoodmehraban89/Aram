"""Locked-year immutability triggers + hash-chained audit + reopen (D-07).

Revision ID: 20261203_04
Revises: 20261203_03
"""

import sqlalchemy as sa
from alembic import op

from aram_backend.db_triggers import install_triggers
from aram_backend.models import AuditEntry, ReopenRequest

revision = "20261203_04"
down_revision = "20261203_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()
    if "reopen_requests" not in tables:
        ReopenRequest.__table__.create(bind=bind)
    if "audit_entries" not in tables:
        AuditEntry.__table__.create(bind=bind)
    install_triggers(bind)


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    from aram_backend.db_triggers import _YEAR_TABLES

    names = [
        f"aram_lock_{t}_{op}"
        for t in _YEAR_TABLES
        for op in ("insert", "update", "delete")
    ]
    names += ["aram_audit_update", "aram_audit_delete",
              "aram_fiscal_year_transition", "aram_fiscal_year_no_delete"]
    for name in names:
        if dialect == "sqlite":
            bind.execute(sa.text(f"DROP TRIGGER IF EXISTS {name}"))
        else:
            # Postgres triggers are table-scoped; drop via IF EXISTS on each table.
            for t in list(_YEAR_TABLES) + ["audit_entries", "fiscal_years"]:
                bind.execute(sa.text(f"DROP TRIGGER IF EXISTS {name} ON {t}"))
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()
    if "audit_entries" in tables:
        op.drop_table("audit_entries")
    if "reopen_requests" in tables:
        op.drop_table("reopen_requests")
