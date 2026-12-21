"""Versioned 1404 ledger imports, previews and mapping lineage.

Revision ID: 20261221_16
Revises: 20261221_15
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261221_16"
down_revision = "20261221_15"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ledger_source_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "year_id",
            sa.Integer(),
            sa.ForeignKey("fiscal_years.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_document_id",
            sa.Integer(),
            sa.ForeignKey("source_documents.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "mapping_version_id",
            sa.Integer(),
            sa.ForeignKey("mapping_source_versions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("file_hash", sa.String(64), nullable=False),
        sa.Column("filename", sa.String(512), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "comparative_row_count", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("skipped_row_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("matched_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ambiguous_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unmatched_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("incomplete_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("extension_cell_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.String(128), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("year_id", "version", name="uq_ledger_source_year_version"),
        sa.UniqueConstraint(
            "year_id",
            "source_document_id",
            "mapping_version_id",
            "version",
            name="uq_ledger_source_document_mapping_version",
        ),
        sa.CheckConstraint("version > 0", name="positive_ledger_source_version"),
    )
    op.create_index(
        "ix_ledger_source_versions_year_id", "ledger_source_versions", ["year_id"]
    )

    op.create_table(
        "ledger_source_previews",
        sa.Column("preview_id", sa.String(36), primary_key=True),
        sa.Column(
            "year_id",
            sa.Integer(),
            sa.ForeignKey("fiscal_years.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "mapping_version_id",
            sa.Integer(),
            sa.ForeignKey("mapping_source_versions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("file_hash", sa.String(64), nullable=False),
        sa.Column("filename", sa.String(512), nullable=False),
        sa.Column("preview_json", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "confirmed_version_id",
            sa.Integer(),
            sa.ForeignKey("ledger_source_versions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_ledger_source_previews_year_id", "ledger_source_previews", ["year_id"]
    )
    op.create_index(
        "ix_ledger_source_previews_user_id", "ledger_source_previews", ["user_id"]
    )

    op.create_table(
        "ledger_source_receipts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "year_id",
            sa.Integer(),
            sa.ForeignKey("fiscal_years.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "preview_id",
            sa.String(36),
            sa.ForeignKey("ledger_source_previews.preview_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "ledger_source_version_id",
            sa.Integer(),
            sa.ForeignKey("ledger_source_versions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("file_hash", sa.String(64), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "year_id", "request_key", name="uq_ledger_source_receipt_request"
        ),
        sa.UniqueConstraint("preview_id", name="uq_ledger_source_receipt_preview"),
        sa.UniqueConstraint(
            "ledger_source_version_id", name="uq_ledger_source_receipt_version"
        ),
    )
    op.create_index(
        "ix_ledger_source_receipts_year_id", "ledger_source_receipts", ["year_id"]
    )

    columns = {
        column["name"] for column in sa.inspect(op.get_bind()).get_columns("ledger_balances")
    }
    additions = (
        sa.Column(
            "ledger_source_version_id",
            sa.Integer(),
            sa.ForeignKey("ledger_source_versions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "mapping_source_entry_id",
            sa.Integer(),
            sa.ForeignKey("mapping_source_entries.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "mapping_status",
            sa.String(32),
            nullable=False,
            server_default="not_resolved",
        ),
        sa.Column(
            "mapping_candidate_entry_ids_json",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column("period_turnover", sa.BigInteger(), nullable=True),
        sa.Column(
            "source_columns_json",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    for column in additions:
        if column.name not in columns:
            op.add_column("ledger_balances", column)
    op.create_index(
        "ix_ledger_balances_ledger_source_version_id",
        "ledger_balances",
        ["ledger_source_version_id"],
    )
    op.create_index(
        "ix_ledger_balances_mapping_source_entry_id",
        "ledger_balances",
        ["mapping_source_entry_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ledger_balances_mapping_source_entry_id", table_name="ledger_balances"
    )
    op.drop_index(
        "ix_ledger_balances_ledger_source_version_id", table_name="ledger_balances"
    )
    columns = {
        column["name"] for column in sa.inspect(op.get_bind()).get_columns("ledger_balances")
    }
    for name in (
        "source_columns_json",
        "period_turnover",
        "mapping_candidate_entry_ids_json",
        "mapping_status",
        "mapping_source_entry_id",
        "ledger_source_version_id",
    ):
        if name in columns:
            op.drop_column("ledger_balances", name)
    op.drop_index(
        "ix_ledger_source_receipts_year_id", table_name="ledger_source_receipts"
    )
    op.drop_table("ledger_source_receipts")
    op.drop_index(
        "ix_ledger_source_previews_user_id", table_name="ledger_source_previews"
    )
    op.drop_index(
        "ix_ledger_source_previews_year_id", table_name="ledger_source_previews"
    )
    op.drop_table("ledger_source_previews")
    op.drop_index(
        "ix_ledger_source_versions_year_id", table_name="ledger_source_versions"
    )
    op.drop_table("ledger_source_versions")
