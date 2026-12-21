"""Version the original mapping workbook and preserve every Data-sheet row.

Revision ID: 20261221_13
Revises: 20261205_12
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from aram_backend.db_triggers import install_triggers

revision = "20261221_13"
down_revision = "20261205_12"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _has_index(table: str, name: str) -> bool:
    indexes = sa.inspect(op.get_bind()).get_indexes(table)
    return any(index["name"] == name for index in indexes)


def upgrade() -> None:
    if not _has_table("mapping_source_versions"):
        op.create_table(
            "mapping_source_versions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("year_id", sa.Integer(), nullable=False),
            sa.Column("source_document_id", sa.Integer(), nullable=False),
            sa.Column("file_hash", sa.String(length=64), nullable=False),
            sa.Column("filename", sa.String(length=512), nullable=False),
            sa.Column("version", sa.Integer(), nullable=False),
            sa.Column("row_count", sa.Integer(), nullable=False),
            sa.Column("column_count", sa.Integer(), nullable=False),
            sa.Column("request_key", sa.String(length=128), nullable=False),
            sa.Column("preview_id", sa.String(length=36), nullable=False),
            sa.Column("created_by", sa.String(length=128), nullable=False, server_default=""),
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
            sa.CheckConstraint("version > 0", name="positive_mapping_source_version"),
            sa.ForeignKeyConstraint(["year_id"], ["fiscal_years.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(
                ["source_document_id"], ["source_documents.id"], ondelete="RESTRICT"
            ),
            sa.UniqueConstraint("year_id", "version", name="uq_mapping_source_year_version"),
            sa.UniqueConstraint("year_id", "file_hash", name="uq_mapping_source_year_hash"),
            sa.UniqueConstraint(
                "year_id", "request_key", name="uq_mapping_source_year_request"
            ),
        )
    if not _has_index("mapping_source_versions", "ix_mapping_source_versions_year_id"):
        op.create_index(
            "ix_mapping_source_versions_year_id", "mapping_source_versions", ["year_id"]
        )

    if not _has_table("mapping_source_entries"):
        op.create_table(
            "mapping_source_entries",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("year_id", sa.Integer(), nullable=False),
            sa.Column("mapping_version_id", sa.Integer(), nullable=False),
            sa.Column("source_row", sa.Integer(), nullable=False),
            sa.Column("account_code", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("t1_code", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("cap_class", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("t4_code", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("t4_name", sa.String(length=512), nullable=False, server_default=""),
            sa.Column("entry_type", sa.String(length=32), nullable=False, server_default=""),
            sa.Column("note_raw", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("note_number", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("note_title", sa.String(length=512), nullable=False, server_default=""),
            sa.Column("subnote_title", sa.String(length=512), nullable=False, server_default=""),
            sa.Column(
                "formula_keys_json",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            ),
            sa.Column(
                "raw_values_json",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            ),
            sa.ForeignKeyConstraint(["year_id"], ["fiscal_years.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(
                ["mapping_version_id"],
                ["mapping_source_versions.id"],
                ondelete="RESTRICT",
            ),
            sa.UniqueConstraint(
                "mapping_version_id", "source_row", name="uq_mapping_source_version_row"
            ),
        )
    if not _has_index("mapping_source_entries", "ix_mapping_source_entries_year_id"):
        op.create_index(
            "ix_mapping_source_entries_year_id", "mapping_source_entries", ["year_id"]
        )
    if not _has_index(
        "mapping_source_entries", "ix_mapping_source_entries_mapping_version_id"
    ):
        op.create_index(
            "ix_mapping_source_entries_mapping_version_id",
            "mapping_source_entries",
            ["mapping_version_id"],
        )
    if not _has_index("mapping_source_entries", "ix_mapping_source_entries_account_code"):
        op.create_index(
            "ix_mapping_source_entries_account_code",
            "mapping_source_entries",
            ["account_code"],
        )

    if not _has_table("mapping_source_previews"):
        op.create_table(
            "mapping_source_previews",
            sa.Column("preview_id", sa.String(length=36), primary_key=True),
            sa.Column("year_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("file_hash", sa.String(length=64), nullable=False),
            sa.Column("filename", sa.String(length=512), nullable=False),
            sa.Column(
                "preview_json",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            ),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("confirmed_version_id", sa.Integer(), nullable=True),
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
            sa.ForeignKeyConstraint(["year_id"], ["fiscal_years.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(
                ["confirmed_version_id"],
                ["mapping_source_versions.id"],
                ondelete="RESTRICT",
            ),
        )
    if not _has_index("mapping_source_previews", "ix_mapping_source_previews_year_id"):
        op.create_index(
            "ix_mapping_source_previews_year_id", "mapping_source_previews", ["year_id"]
        )
    if not _has_index("mapping_source_previews", "ix_mapping_source_previews_user_id"):
        op.create_index(
            "ix_mapping_source_previews_user_id", "mapping_source_previews", ["user_id"]
        )

    if not _has_table("mapping_source_receipts"):
        op.create_table(
            "mapping_source_receipts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("year_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("preview_id", sa.String(length=36), nullable=False),
            sa.Column("mapping_version_id", sa.Integer(), nullable=False),
            sa.Column("file_hash", sa.String(length=64), nullable=False),
            sa.Column("request_key", sa.String(length=128), nullable=False),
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
            sa.ForeignKeyConstraint(["year_id"], ["fiscal_years.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(
                ["preview_id"], ["mapping_source_previews.preview_id"], ondelete="RESTRICT"
            ),
            sa.ForeignKeyConstraint(
                ["mapping_version_id"],
                ["mapping_source_versions.id"],
                ondelete="RESTRICT",
            ),
            sa.UniqueConstraint(
                "year_id", "request_key", name="uq_mapping_source_receipt_request"
            ),
        )
    if not _has_index("mapping_source_receipts", "ix_mapping_source_receipts_year_id"):
        op.create_index(
            "ix_mapping_source_receipts_year_id", "mapping_source_receipts", ["year_id"]
        )

    install_triggers(op.get_bind())


def downgrade() -> None:
    for table, index in (
        ("mapping_source_receipts", "ix_mapping_source_receipts_year_id"),
        ("mapping_source_previews", "ix_mapping_source_previews_user_id"),
        ("mapping_source_previews", "ix_mapping_source_previews_year_id"),
        ("mapping_source_entries", "ix_mapping_source_entries_account_code"),
        ("mapping_source_entries", "ix_mapping_source_entries_mapping_version_id"),
        ("mapping_source_entries", "ix_mapping_source_entries_year_id"),
        ("mapping_source_versions", "ix_mapping_source_versions_year_id"),
    ):
        if _has_table(table) and _has_index(table, index):
            op.drop_index(index, table_name=table)
    for table in (
        "mapping_source_receipts",
        "mapping_source_previews",
        "mapping_source_entries",
        "mapping_source_versions",
    ):
        if _has_table(table):
            op.drop_table(table)
