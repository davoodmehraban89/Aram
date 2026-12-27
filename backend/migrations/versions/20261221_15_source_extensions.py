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
        column["name"] for column in sa.inspect(op.get_bind()).get_columns("ledger_balances")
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
        column["name"] for column in sa.inspect(op.get_bind()).get_columns("ledger_balances")
    }
    if "source_extensions_json" not in columns:
        return
    populated = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT 1 FROM ledger_balances "
                "WHERE COALESCE(CAST(source_extensions_json AS TEXT), '[]') <> '[]' LIMIT 1"
            )
        )
        .first()
    )
    if populated is not None:
        raise RuntimeError(
            "cannot downgrade source-extension schema while ledger source extension metadata is populated"
        )
    op.drop_column("ledger_balances", "source_extensions_json")
