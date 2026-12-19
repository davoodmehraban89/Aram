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
)


def snapshot(data_dir: Path) -> dict:
    connection = sqlite3.connect((data_dir / "aram.db").as_uri() + "?mode=ro", uri=True)
    detail5 = None
    try:
        tables = {}
        for table in TABLES:
            cursor = connection.execute(f'SELECT * FROM "{table}" ORDER BY rowid')
            rows = cursor.fetchall()
            if table == "ledger_balances":
                names = [col[0] for col in cursor.description]
                additions = {"detail5_code", "detail5_name"}
                if additions & set(names):
                    assert additions <= set(names), (
                        "Ledger T5 columns are only partially installed"
                    )
                    indexes = [names.index(name) for name in sorted(additions)]
                    values = [[row[i] for i in indexes] for row in rows]
                    detail5 = {
                        "sha256": hashlib.sha256(
                            json.dumps(values, ensure_ascii=False).encode()
                        ).hexdigest(),
                        "initialized_empty": all(
                            value == "" for row in values for value in row
                        ),
                    }
                    rows = [
                        tuple(value for i, value in enumerate(row) if i not in indexes)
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
    return {"tables": tables, "source_store": files, "ledger_detail5": detail5}


def assert_retained(before: dict, after: dict) -> None:
    for key in ("tables", "source_store"):
        assert before[key] == after[key], f"Retained {key} changed"
    old_detail, new_detail = before["ledger_detail5"], after["ledger_detail5"]
    if old_detail is None and new_detail is not None:
        assert new_detail["initialized_empty"], (
            "Migration populated T5 on previous ledger rows"
        )
    else:
        assert old_detail == new_detail, "Retained ledger T5 values changed"
