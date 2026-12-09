"""Add immutable UUID identity registry and versioned draft workspace sidecar."""

import sqlalchemy as sa
from alembic import op

from aram_backend.workspace_guards import LEGACY_KINDS, install

revision = "20261203_17"
down_revision = "20261203_16"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    existing = set(sa.inspect(conn).get_table_names())
    # Also supports legacy create_all installs that already carry additive tables.
    if "workspace_identities" not in existing:
        op.create_table(
            "workspace_identities",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column(
                "year_id",
                sa.Integer(),
                sa.ForeignKey("fiscal_years.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column("kind", sa.String(16), nullable=False),
            sa.Column("legacy_id", sa.Integer()),
            sa.UniqueConstraint(
                "year_id", "kind", "legacy_id", name="uq_workspace_legacy_identity"
            ),
            sa.CheckConstraint(
                "kind IN ('note', 'row', 'mapping')", name="workspace_identity_kind"
            ),
        )
        op.create_index("ix_workspace_identities_year_id", "workspace_identities", ["year_id"])
    if "workspace_revisions" not in existing:
        op.create_table(
            "workspace_revisions",
            sa.Column(
                "year_id",
                sa.Integer(),
                sa.ForeignKey("fiscal_years.id", ondelete="RESTRICT"),
                primary_key=True,
            ),
            sa.Column("revision", sa.Integer(), primary_key=True),
            sa.Column("source_fingerprint", sa.String(64), nullable=False),
            sa.Column("digest", sa.String(64), nullable=False),
            sa.Column("document", sa.Text(), nullable=False),
            sa.CheckConstraint("revision > 0", name="workspace_revision_positive"),
        )
    if "workspace_heads" not in existing:
        op.create_table(
            "workspace_heads",
            sa.Column(
                "year_id",
                sa.Integer(),
                sa.ForeignKey("fiscal_years.id", ondelete="RESTRICT"),
                primary_key=True,
            ),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.Column("mode", sa.String(16), nullable=False),
            sa.CheckConstraint("revision >= 0", name="workspace_head_nonnegative"),
            sa.CheckConstraint("mode = 'draft'", name="workspace_draft_only"),
        )
    install(conn)


def downgrade() -> None:
    conn = op.get_bind()
    tables = ("workspace_heads", "workspace_revisions", "workspace_identities")
    if any(conn.scalar(sa.text(f"SELECT COUNT(*) FROM {table}")) for table in tables):
        raise RuntimeError(
            "workspace history exists; restore a verified backup, do not destroy identities"
        )
    for table in LEGACY_KINDS:
        name = f"aram_no_identity_reuse_{table}"
        if conn.dialect.name == "postgresql":
            conn.execute(sa.text(f"DROP TRIGGER IF EXISTS {name} ON {table}"))
            conn.execute(sa.text(f"DROP FUNCTION IF EXISTS {name}()"))
        else:
            conn.execute(sa.text(f"DROP TRIGGER IF EXISTS {name}"))
    for table in tables:
        op.drop_table(table)
    if conn.dialect.name == "postgresql":
        for table in ("workspace_identities", "workspace_revisions"):
            for operation in ("insert", "update", "delete"):
                conn.execute(
                    sa.text(f"DROP FUNCTION IF EXISTS aram_immutable_{table}_{operation}()")
                )
