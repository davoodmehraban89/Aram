"""Raw ledger rows: uniqueness per source row instead of per account (D3, P-01).

LedgerBalance now stores one row per source ledger row (no import-time
aggregation) so drill-down to file/sheet/row is preserved. Fresh databases get the
new constraint from the live model; this revision swaps it on pre-existing DBs and
reinstalls the D-07 triggers (batch-alter recreates the table).

Revision ID: 20261203_05
Revises: 20261203_04
"""

import sqlalchemy as sa
from alembic import op

from aram_backend.db_triggers import install_triggers

revision = "20261203_05"
down_revision = "20261203_04"
branch_labels = None
depends_on = None

_OLD = "uq_ledger_balance_year_code_version"
_NEW = "uq_ledger_balance_year_source_row_version"
_NEW_COLS = ["year_id", "source_document_id", "source_row", "import_version"]
_OLD_COLS = ["year_id", "account_full_code", "import_version"]


def _unique_names(bind) -> set:
    inspector = sa.inspect(bind)
    if "ledger_balances" not in inspector.get_table_names():
        return set()
    return {c["name"] for c in inspector.get_unique_constraints("ledger_balances")}


def upgrade() -> None:
    bind = op.get_bind()
    names = _unique_names(bind)
    if not names and "ledger_balances" not in sa.inspect(bind).get_table_names():
        return
    if _OLD in names or _NEW not in names:
        with op.batch_alter_table("ledger_balances") as batch:
            if _OLD in names:
                batch.drop_constraint(_OLD, type_="unique")
            if _NEW not in names:
                batch.create_unique_constraint(_NEW, _NEW_COLS)
        install_triggers(bind)


def downgrade() -> None:
    bind = op.get_bind()
    names = _unique_names(bind)
    if not names and "ledger_balances" not in sa.inspect(bind).get_table_names():
        return
    if _NEW in names or _OLD not in names:
        with op.batch_alter_table("ledger_balances") as batch:
            if _NEW in names:
                batch.drop_constraint(_NEW, type_="unique")
            if _OLD not in names:
                batch.create_unique_constraint(_OLD, _OLD_COLS)
        install_triggers(bind)
