"""Atomic immutable two-sided partial transfers for confirmed 1404 ledger rows."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from aram_backend.db_triggers import install_triggers

revision = "20261230_17"
down_revision = "20261221_16"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _has_index(name: str) -> bool:
    return any(
        item["name"] == name
        for item in sa.inspect(op.get_bind()).get_indexes("ledger_balance_transfers")
    )


def upgrade() -> None:
    rial_type = sa.BigInteger().with_variant(sa.Numeric(), "postgresql")
    if not _has_table("ledger_balance_transfers"):
        op.create_table(
            "ledger_balance_transfers",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "year_id",
                sa.Integer(),
                sa.ForeignKey("fiscal_years.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "ledger_source_version_id",
                sa.Integer(),
                sa.ForeignKey("ledger_source_versions.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "ledger_balance_id",
                sa.Integer(),
                sa.ForeignKey("ledger_balances.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "origin_mapping_entry_id",
                sa.Integer(),
                sa.ForeignKey("mapping_source_entries.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "destination_mapping_entry_id",
                sa.Integer(),
                sa.ForeignKey("mapping_source_entries.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "actor_user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column("amount_rial", rial_type, nullable=False),
            sa.Column("origin_delta_rial", rial_type, nullable=False),
            sa.Column("destination_delta_rial", rial_type, nullable=False),
            sa.Column("request_key", sa.String(128), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("evidence", sa.Text(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.current_timestamp(),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.current_timestamp(),
            ),
            sa.UniqueConstraint(
                "year_id", "request_key", name="uq_ledger_balance_transfer_request"
            ),
            sa.CheckConstraint("amount_rial > 0", name="positive_transfer_amount"),
            sa.CheckConstraint(
                "amount_rial <= 9223372036854775807", name="transfer_amount_int64_max"
            ),
            sa.CheckConstraint(
                "amount_rial = CAST(amount_rial AS BIGINT)", name="transfer_amount_integral"
            ),
            sa.CheckConstraint(
                "origin_delta_rial = CAST(origin_delta_rial AS BIGINT)",
                name="transfer_origin_delta_integral",
            ),
            sa.CheckConstraint(
                "destination_delta_rial = CAST(destination_delta_rial AS BIGINT)",
                name="transfer_destination_delta_integral",
            ),
            sa.CheckConstraint(
                "origin_mapping_entry_id <> destination_mapping_entry_id",
                name="transfer_distinct_mapping_entries",
            ),
            sa.CheckConstraint(
                "origin_delta_rial IN (-amount_rial, amount_rial)",
                name="transfer_origin_delta_matches_amount",
            ),
            sa.CheckConstraint(
                "destination_delta_rial = -origin_delta_rial",
                name="transfer_legs_balance",
            ),
        )
    for name, column in (
        ("ix_ledger_balance_transfers_year_id", "year_id"),
        ("ix_ledger_balance_transfers_ledger_source_version_id", "ledger_source_version_id"),
        ("ix_ledger_balance_transfers_ledger_balance_id", "ledger_balance_id"),
        (
            "ix_ledger_balance_transfers_destination_mapping_entry_id",
            "destination_mapping_entry_id",
        ),
    ):
        if not _has_index(name):
            op.create_index(name, "ledger_balance_transfers", [column])
    install_triggers(op.get_bind())


def downgrade() -> None:
    if _has_table("ledger_balance_transfers"):
        populated = (
            op.get_bind().execute(sa.text("SELECT 1 FROM ledger_balance_transfers LIMIT 1")).first()
        )
        if populated is not None:
            raise RuntimeError(
                "cannot downgrade partial-transfer schema while immutable transfer history is populated"
            )
        for name in (
            "ix_ledger_balance_transfers_destination_mapping_entry_id",
            "ix_ledger_balance_transfers_ledger_balance_id",
            "ix_ledger_balance_transfers_ledger_source_version_id",
            "ix_ledger_balance_transfers_year_id",
        ):
            if _has_index(name):
                op.drop_index(name, table_name="ledger_balance_transfers")
        op.drop_table("ledger_balance_transfers")
    install_triggers(op.get_bind())
