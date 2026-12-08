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
    try:
        tables = {}
        for table in TABLES:
            rows = connection.execute(
                f'SELECT * FROM "{table}" ORDER BY rowid'
            ).fetchall()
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
    return {"tables": tables, "source_store": files}
