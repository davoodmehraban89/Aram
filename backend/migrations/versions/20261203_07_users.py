"""Local users with roles (Phase 7, booklet §7/§12).

Adds the ``users`` table for offline desktop identity: username, role, and a
PBKDF2-HMAC-SHA256 password hash + per-user salt (no plaintext). Fresh databases
get the table from the live model; this revision creates it on pre-existing DBs.

Revision ID: 20261203_07
Revises: 20261203_06
"""

import sqlalchemy as sa
from alembic import op

from aram_backend.models import UserRole

revision = "20261203_07"
down_revision = "20261203_06"
branch_labels = None
depends_on = None


def _has_table(bind, name: str) -> bool:
    return name in sa.inspect(bind).get_table_names()


def upgrade() -> None:
    bind = op.get_bind()
    if _has_table(bind, "users"):
        return
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=128), nullable=False, server_default=""),
        sa.Column(
            "role",
            sa.Enum(UserRole, native_enum=False, length=16),
            nullable=False,
            server_default="PREPARER",
        ),
        sa.Column("password_hash", sa.String(length=128), nullable=False),
        sa.Column("salt", sa.String(length=64), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("username", name="uq_users_username"),
    )
    op.create_index("ix_users_username", "users", ["username"])


def downgrade() -> None:
    bind = op.get_bind()
    if not _has_table(bind, "users"):
        return
    op.drop_index("ix_users_username", table_name="users")
    op.drop_table("users")
