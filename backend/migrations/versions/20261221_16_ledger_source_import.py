"""Versioned 1404 ledger imports, previews and mapping lineage.

Revision ID: 20261221_16
Revises: 20261221_15
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from aram_backend.db_triggers import install_triggers

revision = "20261221_16"
down_revision = "20261221_15"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _has_index(table: str, name: str) -> bool:
    return any(item["name"] == name for item in sa.inspect(op.get_bind()).get_indexes(table))


def upgrade() -> None:
    if not _has_table("ledger_source_versions"):
        op.create_table(
            "ledger_source_versions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "year_id",
                sa.Integer(),
                sa.ForeignKey("fiscal_years.id", ondelete="RESTRICT"),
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
                "comparative_row_count",
                sa.Integer(),
                nullable=False,
                server_default="0",
            ),
            sa.Column("skipped_row_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("matched_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("ambiguous_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("unmatched_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("incomplete_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("extension_cell_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("formula_cell_count", sa.Integer(), nullable=False, server_default="0"),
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
    if _has_table("ledger_source_versions") and not _has_index(
        "ledger_source_versions", "ix_ledger_source_versions_year_id"
    ):
        op.create_index("ix_ledger_source_versions_year_id", "ledger_source_versions", ["year_id"])

    if not _has_table("ledger_source_previews"):
        op.create_table(
            "ledger_source_previews",
            sa.Column("preview_id", sa.String(36), primary_key=True),
            sa.Column(
                "year_id",
                sa.Integer(),
                sa.ForeignKey("fiscal_years.id", ondelete="RESTRICT"),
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
    if _has_table("ledger_source_previews"):
        for name, column in (
            ("ix_ledger_source_previews_year_id", "year_id"),
            ("ix_ledger_source_previews_user_id", "user_id"),
        ):
            if not _has_index("ledger_source_previews", name):
                op.create_index(name, "ledger_source_previews", [column])

    if not _has_table("ledger_source_receipts"):
        op.create_table(
            "ledger_source_receipts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "year_id",
                sa.Integer(),
                sa.ForeignKey("fiscal_years.id", ondelete="RESTRICT"),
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
            sa.UniqueConstraint("year_id", "request_key", name="uq_ledger_source_receipt_request"),
            sa.UniqueConstraint("preview_id", name="uq_ledger_source_receipt_preview"),
            sa.UniqueConstraint(
                "ledger_source_version_id", name="uq_ledger_source_receipt_version"
            ),
        )
    if _has_table("ledger_source_receipts") and not _has_index(
        "ledger_source_receipts", "ix_ledger_source_receipts_year_id"
    ):
        op.create_index("ix_ledger_source_receipts_year_id", "ledger_source_receipts", ["year_id"])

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
        sa.Column(
            "source_formulas_json",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    missing_additions = [column for column in additions if column.name not in columns]
    if missing_additions and op.get_bind().dialect.name == "sqlite":
        # SQLite cannot ALTER TABLE ADD COLUMN with an attached foreign key.
        # Batch recreation preserves existing rows, constraints and indexes.
        with op.batch_alter_table("ledger_balances", recreate="always") as batch:
            for column in missing_additions:
                batch.add_column(column)
    else:
        for column in missing_additions:
            op.add_column("ledger_balances", column)
    for name, column in (
        ("ix_ledger_balances_ledger_source_version_id", "ledger_source_version_id"),
        ("ix_ledger_balances_mapping_source_entry_id", "mapping_source_entry_id"),
    ):
        if not _has_index("ledger_balances", name):
            op.create_index(name, "ledger_balances", [column])
    install_triggers(op.get_bind())


def _has_rows(table: str) -> bool:
    return (
        _has_table(table)
        and op.get_bind().execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first()
        is not None
    )


def _refuse_populated_downgrade() -> None:
    populated = [
        table
        for table in (
            "ledger_source_versions",
            "ledger_source_previews",
            "ledger_source_receipts",
        )
        if _has_rows(table)
    ]
    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns("ledger_balances")
    }
    predicates: list[str] = []
    for name in (
        "ledger_source_version_id",
        "mapping_source_entry_id",
        "period_turnover",
    ):
        if name in columns:
            predicates.append(f"{name} IS NOT NULL")
    if "mapping_status" in columns:
        predicates.append("mapping_status <> 'not_resolved'")
    for name in ("mapping_candidate_entry_ids_json", "source_columns_json", "source_formulas_json"):
        if name in columns:
            predicates.append(f"COALESCE(CAST({name} AS TEXT), '[]') <> '[]'")
    if predicates and op.get_bind().execute(
        sa.text(
            "SELECT 1 FROM ledger_balances WHERE "
            + " OR ".join(predicates)
            + " LIMIT 1"
        )
    ).first():
        populated.append("ledger_balances(new source provenance columns)")
    if populated:
        raise RuntimeError(
            "cannot downgrade ledger-source import schema while source previews, "
            "receipts, versions, or ledger provenance are populated: "
            + ", ".join(populated)
        )


def downgrade() -> None:
    _refuse_populated_downgrade()
    for name in (
        "ix_ledger_balances_mapping_source_entry_id",
        "ix_ledger_balances_ledger_source_version_id",
    ):
        if _has_index("ledger_balances", name):
            op.drop_index(name, table_name="ledger_balances")
    columns = {
        column["name"] for column in sa.inspect(op.get_bind()).get_columns("ledger_balances")
    }
    removable = (
        "source_formulas_json",
        "source_columns_json",
        "period_turnover",
        "mapping_candidate_entry_ids_json",
        "mapping_status",
        "mapping_source_entry_id",
        "ledger_source_version_id",
    )
    present = [name for name in removable if name in columns]
    if present and op.get_bind().dialect.name == "sqlite":
        # SQLite cannot DROP a column that participates in a table-level FK.
        # Batch recreation removes the new FK columns atomically while retaining
        # every pre-existing ledger column, constraint and index.
        with op.batch_alter_table("ledger_balances", recreate="always") as batch:
            for name in present:
                batch.drop_column(name)
    else:
        for name in present:
            op.drop_column("ledger_balances", name)
    for table, indexes in (
        ("ledger_source_receipts", ("ix_ledger_source_receipts_year_id",)),
        (
            "ledger_source_previews",
            ("ix_ledger_source_previews_user_id", "ix_ledger_source_previews_year_id"),
        ),
        ("ledger_source_versions", ("ix_ledger_source_versions_year_id",)),
    ):
        if _has_table(table):
            for name in indexes:
                if _has_index(table, name):
                    op.drop_index(name, table_name=table)
            op.drop_table(table)
    install_triggers(op.get_bind())
