"""Join the two pre-existing migration branches before new product migrations.

Revision ID: 20261221_14
Revises: 20261203_22, 20261221_13
"""

from __future__ import annotations

revision = "20261221_14"
down_revision = ("20261203_22", "20261221_13")
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Both parent branches are additive and guarded by column/table existence.
    # This revision intentionally changes no schema; it establishes one Alembic head.
    pass


def downgrade() -> None:
    # Keep the merge reversible only as a no-op; splitting the migration graph
    # would reintroduce multiple heads and is not a supported application state.
    pass
