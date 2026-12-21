"""Preserve non-contract source cells as auditable row metadata.

Revision ID: 20261221_15
Revises: 20261221_14
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261221_15"
down_revision = "20261221_14"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns("ledger_balances")
    }
    if "source_extensions_json" not in columns:
        op.add_column(
            "ledger_balances",
            sa.Column(
                "source_extensions_json",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            ),
        )


def downgrade() -> None:
    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns("ledger_balances")
    }
    if "source_extensions_json" in columns:
        op.drop_column("ledger_balances", "source_extensions_json")
