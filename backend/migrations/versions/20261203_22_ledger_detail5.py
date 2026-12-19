"""Preserve the fifth detail level on raw ledger rows."""

from alembic import op
from sqlalchemy import Column, String, inspect, text

revision = "20261203_22"
down_revision = "20261203_21"
branch_labels = None
depends_on = None

TABLE = "ledger_balances"
FIELDS = {"detail5_code": 128, "detail5_name": 512}


def upgrade() -> None:
    # The initial migration creates tables from current model metadata.
    present = {column["name"] for column in inspect(op.get_bind()).get_columns(TABLE)}
    for name, length in FIELDS.items():
        if name not in present:
            op.add_column(TABLE, Column(name, String(length), nullable=False, server_default=""))


def downgrade() -> None:
    if op.get_bind().scalar(
        text("SELECT COUNT(*) FROM ledger_balances WHERE detail5_code <> '' OR detail5_name <> ''")
    ):
        raise RuntimeError("ledger detail level 5 is populated; restore a compatible backup")
    for name in reversed(FIELDS):
        op.drop_column(TABLE, name)
