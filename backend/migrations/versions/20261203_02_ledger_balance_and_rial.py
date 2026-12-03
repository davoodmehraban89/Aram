"""LedgerBalance table + exact integer-rial money column (D-01, D-03).

Revision ID: 20261203_02
Revises: 20260820_01

The initial revision uses ``Base.metadata.create_all``, so on a fresh database
the table may already exist; creation is therefore guarded. The money column is
converted to ``BIGINT`` (the ``Rial`` TypeDecorator's impl) in batch mode so the
migration runs identically on SQLite and PostgreSQL (P-11).
"""

import sqlalchemy as sa
from alembic import op

from aram_backend.models import LedgerBalance

revision = "20261203_02"
down_revision = "20260820_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "ledger_balances" not in inspector.get_table_names():
        # Use the model table so naming conventions match create_all exactly.
        LedgerBalance.__table__.create(bind=bind)
    with op.batch_alter_table("statement_lines") as batch:
        batch.alter_column(
            "mapped_total",
            existing_type=sa.Numeric(24, 4),
            type_=sa.BigInteger(),
            existing_nullable=True,
        )


def downgrade() -> None:
    with op.batch_alter_table("statement_lines") as batch:
        batch.alter_column(
            "mapped_total",
            existing_type=sa.BigInteger(),
            type_=sa.Numeric(24, 4),
            existing_nullable=True,
        )
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "ledger_balances" in inspector.get_table_names():
        op.drop_table("ledger_balances")
