"""Build-time statement-line evidence; historical missing lineage remains NULL."""

import sqlalchemy as sa
from alembic import op

revision = "20261203_14"
down_revision = "20261203_13"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not any(
        c["name"] == "lineage_json"
        for c in sa.inspect(op.get_bind()).get_columns("statement_lines")
    ):
        op.add_column("statement_lines", sa.Column("lineage_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("statement_lines", "lineage_json")
