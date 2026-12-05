"""manual_inputs.provenance — official-workbook fixtures vs real evidence (Q2).

Booklet 3.1 §3 Q2: the golden/demo manual inputs are transcribed from the
owner's official workbook (provenance ``official_workbook_fixture``) and are
for TEST/DEMO only. Real-mode year approval MUST reject an approved input
carrying this provenance — real inputs require real owner evidence
(``owner_document`` / ``signed_confirmation``). Default ``owner_document``
keeps existing rows real-mode-safe.

Revision ID: 20261205_12
Revises: 20261205_11
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261205_12"
down_revision = "20261205_11"
branch_labels = None
depends_on = None


def _has_column(bind) -> bool:
    inspector = sa.inspect(bind)
    if "manual_inputs" not in inspector.get_table_names():
        return False
    return any(c["name"] == "provenance" for c in inspector.get_columns("manual_inputs"))


def upgrade() -> None:
    bind = op.get_bind()
    if "manual_inputs" not in sa.inspect(bind).get_table_names():
        return
    # Fresh DBs are created from the live model (which already has provenance);
    # only pre-existing DBs need the add. Column-only batch: valid provenance is
    # enforced in the service layer (manual_input._PROVENANCES) — a DB CHECK added
    # in the same batch as a new column triggers a SQLite reflection cycle.
    if not _has_column(bind):
        with op.batch_alter_table("manual_inputs") as batch:
            batch.add_column(
                sa.Column(
                    "provenance",
                    sa.String(length=32),
                    nullable=False,
                    server_default="owner_document",
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    if "manual_inputs" not in sa.inspect(bind).get_table_names():
        return
    if _has_column(bind):
        with op.batch_alter_table("manual_inputs") as batch:
            batch.drop_column("provenance")
