"""Preserve the full XLSX MIME without rewriting source bytes or metadata."""

from alembic import op
from sqlalchemy import String, text

revision = "20261203_21"
down_revision = "20261203_20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # SQLite never enforced VARCHAR length. Avoid copying an FK-referenced
    # source table merely to change an unenforced type declaration.
    if op.get_bind().dialect.name == "postgresql":
        op.alter_column("source_files", "content_type", existing_type=String(64), type_=String(128))


def downgrade() -> None:
    conn = op.get_bind()
    if conn.scalar(text("SELECT COUNT(*) FROM source_files WHERE length(content_type) > 64")):
        raise RuntimeError("long source MIME exists; restore a verified compatible backup")
    if conn.dialect.name == "postgresql":
        op.alter_column("source_files", "content_type", existing_type=String(128), type_=String(64))
