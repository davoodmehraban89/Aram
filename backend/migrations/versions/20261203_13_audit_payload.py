"""Recoverable hash-bound audit payload; unknown historical contents stay NULL."""

import sqlalchemy as sa
from alembic import op

revision = "20261203_13"
down_revision = "20261205_12"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = sa.inspect(op.get_bind()).get_columns("audit_entries")
    if not any(c["name"] == "payload_json" for c in columns):
        op.add_column("audit_entries", sa.Column("payload_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("audit_entries", "payload_json")
