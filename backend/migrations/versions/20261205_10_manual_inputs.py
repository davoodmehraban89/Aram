"""Documented manual inputs with two-person approval (B1-09/F1-03; ADR-043).

Owner/analyst figures absent from every ledger enter the product only through the
``manual_inputs`` table: a maker creates a pending input citing reason + evidence,
a different checker approves it. Exactly one of value_mr / value_text is set.
Fresh databases get the table from the live model; this revision creates it on
pre-existing DBs and (re)installs the year-lock triggers for it.

Revision ID: 20261205_10
Revises: 20261204_09
"""

import sqlalchemy as sa
from alembic import op

from aram_backend.db_triggers import install_triggers

revision = "20261205_10"
down_revision = "20261204_09"
branch_labels = None
depends_on = None


def _has_table(bind, name: str) -> bool:
    return name in sa.inspect(bind).get_table_names()


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_table(bind, "manual_inputs"):
        op.create_table(
            "manual_inputs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "year_id",
                sa.Integer(),
                sa.ForeignKey("fiscal_years.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column("key", sa.String(length=128), nullable=False),
            sa.Column("value_mr", sa.Integer(), nullable=True),
            sa.Column("value_text", sa.Text(), nullable=True),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("evidence", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
            sa.Column("created_by", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("approved_by", sa.String(length=128), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint(
                "year_id", "key", "version", name="uq_manual_input_year_key_version"
            ),
            sa.CheckConstraint("version > 0", name="positive_manual_input_version"),
            sa.CheckConstraint(
                "(value_mr IS NULL) <> (value_text IS NULL)",
                name="manual_input_exactly_one_value",
            ),
            sa.CheckConstraint(
                "status IN ('pending', 'approved', 'rejected')", name="manual_input_status_valid"
            ),
        )
        op.create_index("ix_manual_inputs_year_id", "manual_inputs", ["year_id"])
        op.create_index("ix_manual_inputs_key", "manual_inputs", ["key"])
    install_triggers(bind)


def downgrade() -> None:
    bind = op.get_bind()
    if not _has_table(bind, "manual_inputs"):
        return
    op.drop_index("ix_manual_inputs_key", table_name="manual_inputs")
    op.drop_index("ix_manual_inputs_year_id", table_name="manual_inputs")
    op.drop_table("manual_inputs")
    # Dropping the table auto-drops its triggers; do NOT reinstall here, because
    # install_triggers iterates every year-owned table (incl. the one just gone).
