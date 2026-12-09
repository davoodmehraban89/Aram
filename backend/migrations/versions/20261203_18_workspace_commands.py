"""Immutable draft editor command receipts; no runtime cutover."""

import sqlalchemy as sa
from alembic import op

from aram_backend.workspace_guards import install

revision = "20261203_18"
down_revision = "20261203_17"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    if "workspace_commands" not in sa.inspect(conn).get_table_names():
        op.create_table(
            "workspace_commands",
            sa.Column(
                "year_id",
                sa.Integer(),
                sa.ForeignKey("fiscal_years.id", ondelete="RESTRICT"),
                primary_key=True,
            ),
            sa.Column("actor", sa.String(128), primary_key=True),
            sa.Column("request_key", sa.String(128), primary_key=True),
            sa.Column("command_hash", sa.String(64), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(
                ["year_id", "revision"],
                ["workspace_revisions.year_id", "workspace_revisions.revision"],
                ondelete="RESTRICT",
            ),
            sa.CheckConstraint("revision > 0", name="workspace_command_revision_positive"),
        )
    install(conn)


def downgrade() -> None:
    conn = op.get_bind()
    if conn.scalar(sa.text("SELECT COUNT(*) FROM workspace_commands")):
        raise RuntimeError("workspace command receipts exist; restore a verified backup")
    op.drop_table("workspace_commands")
    if conn.dialect.name == "postgresql":
        for operation in ("insert", "update", "delete"):
            conn.execute(
                sa.text(f"DROP FUNCTION IF EXISTS aram_immutable_workspace_commands_{operation}()")
            )
