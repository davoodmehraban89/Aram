"""Read-only upgrade evidence: retain counts/digests, never credentials or rows."""

import hashlib
import json
import sqlite3
from pathlib import Path

TABLES = (
    "companies",
    "fiscal_years",
    "users",
    "account_versions",
    "ledger_balances",
    "note_definitions",
    "note_rows",
    "mapping_rules",
    "source_files",
    "source_documents",
    "financial_statements",
    "statement_lines",
    "ledger_source_previews",
    "ledger_source_versions",
    "ledger_source_receipts",
)

LEDGER_ADDITIVE_COLUMNS = {
    "detail5": {"detail5_code": "", "detail5_name": ""},
    "source_extensions": {"source_extensions_json": []},
    "source_columns": {"source_columns_json": []},
    "source_formulas": {"source_formulas_json": []},
    "period_turnover": {"period_turnover": None},
    "source_import_links": {
        "ledger_source_version_id": None,
        "mapping_source_entry_id": None,
        "mapping_status": "not_resolved",
        "mapping_candidate_entry_ids_json": [],
    },
}


def _digest(values: list) -> str:
    return hashlib.sha256(json.dumps(values, ensure_ascii=False, default=str).encode()).hexdigest()


def _is_default(value, expected) -> bool:
    if expected == []:
        if value is None:
            return True
        try:
            return json.loads(value) == [] if isinstance(value, str) else value == []
        except (TypeError, ValueError):
            return False
    return value == expected


def snapshot(data_dir: Path) -> dict:
    connection = sqlite3.connect((data_dir / "aram.db").as_uri() + "?mode=ro", uri=True)
    ledger_additions = {}
    try:
        existing_tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        tables = {}
        for table in TABLES:
            if table not in existing_tables:
                tables[table] = None
                continue
            cursor = connection.execute(f'SELECT * FROM "{table}" ORDER BY rowid')
            rows = cursor.fetchall()
            if table == "ledger_balances":
                names = [col[0] for col in cursor.description]
                remove_indexes = set()
                for group, defaults in LEDGER_ADDITIVE_COLUMNS.items():
                    columns = tuple(defaults)
                    present = [name for name in columns if name in names]
                    if present:
                        assert len(present) == len(columns), (
                            f"Ledger additive group {group} is only partially installed"
                        )
                        indexes = [names.index(name) for name in columns]
                        values = [[row[index] for index in indexes] for row in rows]
                        ledger_additions[group] = {
                            "sha256": _digest(values),
                            "initialized_empty": all(
                                _is_default(value, expected)
                                for row in values
                                for value, expected in zip(row, defaults.values(), strict=True)
                            ),
                        }
                        remove_indexes.update(indexes)
                    else:
                        ledger_additions[group] = None
                rows = [
                    tuple(value for index, value in enumerate(row) if index not in remove_indexes)
                    for row in rows
                ]
            encoded = json.dumps(rows, ensure_ascii=False, default=str).encode()
            tables[table] = {
                "count": len(rows),
                "sha256": hashlib.sha256(encoded).hexdigest(),
            }
    finally:
        connection.close()
    store = data_dir / "source_store"
    files = {
        str(path.relative_to(store)).replace("\\", "/"): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        for path in sorted(store.rglob("*"))
        if path.is_file()
    }
    return {
        "tables": tables,
        "source_store": files,
        "ledger_additions": ledger_additions,
    }


def assert_retained(before: dict, after: dict) -> None:
    for table in TABLES:
        old = before["tables"].get(table)
        new = after["tables"].get(table)
        if old is None and new is not None:
            assert new["count"] == 0, f"New table {table} was unexpectedly populated"
        else:
            assert old == new, f"Retained table {table} changed"

    assert before["source_store"] == after["source_store"], "Retained source_store changed"

    for group in LEDGER_ADDITIVE_COLUMNS:
        old = before["ledger_additions"].get(group)
        new = after["ledger_additions"].get(group)
        if old is None and new is not None:
            assert new["initialized_empty"], (
                f"New ledger {group} columns were not initialized to safe defaults"
            )
        else:
            assert old == new, f"Retained ledger {group} values changed"
