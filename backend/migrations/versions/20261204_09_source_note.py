"""Preserve the note the source row itself assigns (R3, booklet 2.1).

The canonical ledger assigns a note per ROW: one account can feed two different
notes (measured on 1404: account 718291 posts to both note 6 and note 9). An
account-level mapping alone cannot express that, so the row's own assignment is
stored and the engine honours it when present.

Revision ID: 20261204_09
Revises: 20261204_08
"""

import sqlalchemy as sa
from alembic import op

from aram_backend.db_triggers import install_triggers

revision = "20261204_09"
down_revision = "20261204_08"
branch_labels = None
depends_on = None


def _has_column(bind) -> bool:
    inspector = sa.inspect(bind)
    if "ledger_balances" not in inspector.get_table_names():
        return False
    return any(c["name"] == "source_note" for c in inspector.get_columns("ledger_balances"))


def upgrade() -> None:
    bind = op.get_bind()
    if "ledger_balances" not in sa.inspect(bind).get_table_names():
        return
    if not _has_column(bind):
        with op.batch_alter_table("ledger_balances") as batch:
            batch.add_column(
                sa.Column("source_note", sa.String(32), nullable=False, server_default="")
            )
        install_triggers(bind)


def downgrade() -> None:
    bind = op.get_bind()
    if "ledger_balances" not in sa.inspect(bind).get_table_names():
        return
    if _has_column(bind):
        with op.batch_alter_table("ledger_balances") as batch:
            batch.drop_column("source_note")
        install_triggers(bind)
