"""Preserve the detail-note (یادداشت جزء) the source row assigns (Q1, booklet 3.1).

Pure-ledger disclosure notes print one line per *detail-note group*: the source
ledger's «یادداشت جزء» column labels each row with the disclosure line it belongs
to (e.g. «پیمانکاران جاری», «خرید مواد اولیه» for note 13). Persisting it lets the
note-table engine group mapped accounts into their printed display lines without
guessing (booklet §8 rule 11). Backward-compatible: existing rows default to "".

Revision ID: 20261205_11
Revises: 20261205_10
"""

import sqlalchemy as sa
from alembic import op

from aram_backend.db_triggers import install_triggers

revision = "20261205_11"
down_revision = "20261205_10"
branch_labels = None
depends_on = None


def _has_column(bind) -> bool:
    inspector = sa.inspect(bind)
    if "ledger_balances" not in inspector.get_table_names():
        return False
    return any(c["name"] == "source_detail_note" for c in inspector.get_columns("ledger_balances"))


def upgrade() -> None:
    bind = op.get_bind()
    if "ledger_balances" not in sa.inspect(bind).get_table_names():
        return
    if not _has_column(bind):
        with op.batch_alter_table("ledger_balances") as batch:
            batch.add_column(
                sa.Column("source_detail_note", sa.String(256), nullable=False, server_default="")
            )
        install_triggers(bind)


def downgrade() -> None:
    bind = op.get_bind()
    if "ledger_balances" not in sa.inspect(bind).get_table_names():
        return
    if _has_column(bind):
        with op.batch_alter_table("ledger_balances") as batch:
            batch.drop_column("source_detail_note")
        install_triggers(bind)
