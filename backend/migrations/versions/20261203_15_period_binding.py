"""Bind current/prior presentation to the persisted build, legacy stays NULL."""

import sqlalchemy as sa
from alembic import op

revision = "20261203_15"
down_revision = "20261203_14"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not any(
        c["name"] == "presentation_json"
        for c in sa.inspect(op.get_bind()).get_columns("financial_statements")
    ):
        op.add_column(
            "financial_statements", sa.Column("presentation_json", sa.JSON(), nullable=True)
        )


def downgrade() -> None:
    op.drop_column("financial_statements", "presentation_json")
