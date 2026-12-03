"""Preserve the signed statement balance (مانده صورت مالی) on raw ledger rows.

Reclassified source rows carry only the signed statement-balance figure and leave
OPENING/Debit/Credit/CLOSING empty. The tolerant import keeps those rows (exact
zero for the empty money cells) and stores the statement balance here so the
compute layer can build statements that reconcile rial-for-rial with the official
workbooks (Phase 4 golden). Nullable BIGINT via the Rial type (P-02 exact rial).

Revision ID: 20261203_06
Revises: 20261203_05
"""

import sqlalchemy as sa
from alembic import op

from aram_backend.db_triggers import install_triggers

revision = "20261203_06"
down_revision = "20261203_05"
branch_labels = None
depends_on = None


def _has_column(bind) -> bool:
    inspector = sa.inspect(bind)
    if "ledger_balances" not in inspector.get_table_names():
        return False
    return any(c["name"] == "statement_balance" for c in inspector.get_columns("ledger_balances"))


def upgrade() -> None:
    bind = op.get_bind()
    if "ledger_balances" not in sa.inspect(bind).get_table_names():
        return
    if not _has_column(bind):
        with op.batch_alter_table("ledger_balances") as batch:
            batch.add_column(sa.Column("statement_balance", sa.BigInteger(), nullable=True))
        install_triggers(bind)


def downgrade() -> None:
    bind = op.get_bind()
    if "ledger_balances" not in sa.inspect(bind).get_table_names():
        return
    if _has_column(bind):
        with op.batch_alter_table("ledger_balances") as batch:
            batch.drop_column("statement_balance")
        install_triggers(bind)
