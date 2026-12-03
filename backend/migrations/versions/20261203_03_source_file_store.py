"""Content-addressed source file storage (D-06).

Revision ID: 20261203_03
Revises: 20261203_02
"""

import sqlalchemy as sa
from alembic import op

from aram_backend.models import SourceFile

revision = "20261203_03"
down_revision = "20261203_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "source_files" not in inspector.get_table_names():
        SourceFile.__table__.create(bind=bind)
    columns = {c["name"] for c in inspector.get_columns("source_documents")}
    if "source_file_hash" not in columns:
        with op.batch_alter_table("source_documents") as batch:
            batch.add_column(
                sa.Column(
                    "source_file_hash",
                    sa.String(64),
                    sa.ForeignKey("source_files.sha256", ondelete="RESTRICT"),
                    nullable=True,
                )
            )


def downgrade() -> None:
    with op.batch_alter_table("source_documents") as batch:
        batch.drop_column("source_file_hash")
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "source_files" in inspector.get_table_names():
        op.drop_table("source_files")
