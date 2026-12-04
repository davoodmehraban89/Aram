"""Server-side auth sessions + login lockout (R1, booklet 2.1).

Adds ``auth_sessions`` (only the SHA-256 hash of a random 256-bit bearer token is
stored) and per-user lockout / PBKDF2 work-factor columns. Existing users keep
their legacy 200,000-round hashes (``password_rounds`` server_default) and are
transparently rehashed to 600,000 on first successful login.

Revision ID: 20261204_08
Revises: 20261203_07
"""

import sqlalchemy as sa
from alembic import op

revision = "20261204_08"
down_revision = "20261203_07"
branch_labels = None
depends_on = None


def _has_table(bind, name: str) -> bool:
    return name in sa.inspect(bind).get_table_names()


def _has_column(bind, table: str, column: str) -> bool:
    return column in {c["name"] for c in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    if _has_table(bind, "users"):
        if not _has_column(bind, "users", "password_rounds"):
            op.add_column(
                "users",
                sa.Column("password_rounds", sa.Integer(), nullable=False, server_default="200000"),
            )
        if not _has_column(bind, "users", "failed_login_count"):
            op.add_column(
                "users",
                sa.Column("failed_login_count", sa.Integer(), nullable=False, server_default="0"),
            )
        if not _has_column(bind, "users", "locked_until"):
            op.add_column(
                "users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True)
            )
    if not _has_table(bind, "auth_sessions"):
        op.create_table(
            "auth_sessions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("token_hash", name="uq_auth_sessions_token_hash"),
        )
        op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
        op.create_index("ix_auth_sessions_token_hash", "auth_sessions", ["token_hash"])


def downgrade() -> None:
    bind = op.get_bind()
    if _has_table(bind, "auth_sessions"):
        op.drop_index("ix_auth_sessions_token_hash", table_name="auth_sessions")
        op.drop_index("ix_auth_sessions_user_id", table_name="auth_sessions")
        op.drop_table("auth_sessions")
    if _has_table(bind, "users"):
        for col in ("locked_until", "failed_login_count", "password_rounds"):
            if _has_column(bind, "users", col):
                op.drop_column("users", col)
