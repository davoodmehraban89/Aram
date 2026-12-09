"""Explicit opt-in legacy-write refusal; no financial activation."""

import sqlalchemy as sa
from alembic import op

from aram_backend.workspace_fence import TABLES, install

revision = "20261203_19"
down_revision = "20261203_18"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    existing = set(sa.inspect(conn).get_table_names())
    if "workspace_seals" not in existing:
        op.create_table(
            "workspace_seals",
            sa.Column("year_id", sa.Integer(), primary_key=True),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.Column("actor", sa.String(128), nullable=False),
            sa.Column("digest", sa.String(64), nullable=False),
            sa.ForeignKeyConstraint(
                ["year_id", "revision"],
                ["workspace_revisions.year_id", "workspace_revisions.revision"],
                ondelete="RESTRICT",
            ),
        )
    if "workspace_writer_barrier" not in existing:
        op.create_table(
            "workspace_writer_barrier",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("generation", sa.Integer(), nullable=False),
            sa.CheckConstraint("id = 1", name="workspace_barrier_singleton"),
            sa.CheckConstraint("generation >= 0", name="workspace_barrier_nonnegative"),
        )
    install(conn)


def downgrade() -> None:
    conn = op.get_bind()
    if conn.scalar(sa.text("SELECT COUNT(*) FROM workspace_seals")):
        raise RuntimeError("workspace seals exist; restore a verified backup")
    for table in (*TABLES, "workspace_seals", "workspace_writer_barrier"):
        for operation in ("insert", "update", "delete", "truncate"):
            name = f"aram_fence_{table}_{operation}"
            if operation == "truncate" and conn.dialect.name == "sqlite":
                continue
            suffix = f" ON {table}" if conn.dialect.name == "postgresql" else ""
            conn.execute(sa.text(f"DROP TRIGGER IF EXISTS {name}{suffix}"))
            if conn.dialect.name == "postgresql":
                conn.execute(sa.text(f"DROP FUNCTION IF EXISTS {name}()"))
    op.drop_table("workspace_seals")
    op.drop_table("workspace_writer_barrier")
