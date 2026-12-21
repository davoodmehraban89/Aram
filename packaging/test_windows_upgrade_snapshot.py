"""Pure snapshot contract tests; no Windows, app imports or customer data."""

import json
import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from windows_upgrade_snapshot import (
    LEDGER_ADDITIVE_COLUMNS,
    TABLES,
    assert_retained,
    snapshot,
)

NEW_TABLES = {
    "ledger_source_previews",
    "ledger_source_versions",
    "ledger_source_receipts",
}


class SnapshotTests(unittest.TestCase):
    def test_upgrade_manifest_uses_exact_last_delivered_build_and_workflow_reads_it(
        self,
    ):
        root = Path(__file__).resolve().parents[1]
        baseline = json.loads(
            (root / "packaging/upgrade_baseline.json").read_text(encoding="utf-8")
        )
        self.assertEqual(baseline["artifact_id"], 16200815096)
        self.assertEqual(baseline["run_id"], 48130644278)
        self.assertEqual(
            baseline["build_commit"],
            "7e2ba70a378736fed50261b086f2ca71b33f89b2",  # pragma: allowlist secret -- public delivered build Git ID
        )
        self.assertEqual(baseline["filename"], "Aram-Trial-Setup.exe")
        self.assertTrue(re.fullmatch(r"[a-f0-9]{64}", baseline["sha256"]))
        workflow = (root / ".github/workflows/windows-trial.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "artifact-ids: ${{ steps.delivered.outputs.artifact_id }}", workflow
        )
        self.assertIn("run-id: ${{ steps.delivered.outputs.run_id }}", workflow)
        self.assertIn("github.rest.actions.getArtifact", workflow)
        self.assertIn("github.rest.actions.getWorkflowRun", workflow)
        self.assertIn("Get-FileHash $file -Algorithm SHA256", workflow)
        self.assertNotIn("16172940949", workflow)

    def test_read_only_stable_and_detects_data_or_source_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with closing(sqlite3.connect(root / "aram.db")) as db, db:
                for table in TABLES:
                    db.execute(
                        f'CREATE TABLE "{table}" (key TEXT PRIMARY KEY, value TEXT)'
                    )
                    db.execute(
                        f'INSERT INTO "{table}" VALUES (?, ?)',
                        ("synthetic", "retained"),
                    )
            source = root / "source_store" / "synthetic.csv"
            source.parent.mkdir()
            source.write_bytes(b"synthetic financial source")
            before_bytes = (root / "aram.db").read_bytes()
            original = snapshot(root)
            self.assertEqual(original, snapshot(root))
            self.assertEqual(before_bytes, (root / "aram.db").read_bytes())
            self.assertNotIn("retained", str(original))
            source.write_bytes(b"changed source")
            self.assertNotEqual(original, snapshot(root))
            source.write_bytes(b"synthetic financial source")
            with closing(sqlite3.connect(root / "aram.db")) as db, db:
                db.execute("UPDATE users SET value=?", ("changed user",))
            self.assertNotEqual(original, snapshot(root))

    def test_only_empty_new_t5_is_accepted_and_existing_t5_is_retained(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with closing(sqlite3.connect(root / "aram.db")) as db, db:
                for table in TABLES:
                    db.execute(f'CREATE TABLE "{table}" (value TEXT)')
                    db.execute(f'INSERT INTO "{table}" VALUES (?)', ("original",))
            before = snapshot(root)
            with closing(sqlite3.connect(root / "aram.db")) as db, db:
                for column in ("detail5_code", "detail5_name"):
                    db.execute(
                        f"ALTER TABLE ledger_balances ADD COLUMN {column} TEXT NOT NULL DEFAULT ''"
                    )
            migrated = snapshot(root)
            assert_retained(before, migrated)
            with closing(sqlite3.connect(root / "aram.db")) as db, db:
                db.execute("UPDATE ledger_balances SET detail5_code = '01'")
            with self.assertRaisesRegex(AssertionError, "detail5"):
                assert_retained(before, snapshot(root))
            with self.assertRaisesRegex(AssertionError, "detail5"):
                assert_retained(migrated, snapshot(root))
            with closing(sqlite3.connect(root / "aram.db")) as db, db:
                db.execute(
                    "UPDATE ledger_balances SET value = 'changed', detail5_code = ''"
                )
            with self.assertRaisesRegex(AssertionError, "Retained table ledger_balances"):
                assert_retained(before, snapshot(root))

    def test_additive_source_metadata_and_new_tables_must_be_empty_for_old_rows(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            legacy_tables = [table for table in TABLES if table not in NEW_TABLES]
            with closing(sqlite3.connect(root / "aram.db")) as db, db:
                for table in legacy_tables:
                    db.execute(f'CREATE TABLE "{table}" (value TEXT)')
                    db.execute(f'INSERT INTO "{table}" VALUES (?)', ("original",))
            before = snapshot(root)
            with closing(sqlite3.connect(root / "aram.db")) as db, db:
                db.execute(
                    "ALTER TABLE ledger_balances "
                    "ADD COLUMN source_extensions_json TEXT NOT NULL DEFAULT '[]'"
                )
                for table in NEW_TABLES:
                    db.execute(f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY)')
            migrated = snapshot(root)
            assert_retained(before, migrated)

            with closing(sqlite3.connect(root / "aram.db")) as db, db:
                db.execute(
                    "UPDATE ledger_balances SET source_extensions_json='not-empty'"
                )
            with self.assertRaisesRegex(AssertionError, "source_extensions"):
                assert_retained(before, snapshot(root))

            with closing(sqlite3.connect(root / "aram.db")) as db, db:
                db.execute("UPDATE ledger_balances SET source_extensions_json='[]'")
                db.execute("INSERT INTO ledger_source_versions DEFAULT VALUES")
            with self.assertRaisesRegex(AssertionError, "ledger_source_versions"):
                assert_retained(before, snapshot(root))

    def test_every_declared_additive_group_has_an_explicit_default(self):
        self.assertEqual(LEDGER_ADDITIVE_COLUMNS["detail5"], {
            "detail5_code": "",
            "detail5_name": "",
        })
        self.assertEqual(LEDGER_ADDITIVE_COLUMNS["source_extensions"], {
            "source_extensions_json": [],
        })
        self.assertEqual(LEDGER_ADDITIVE_COLUMNS["source_formulas"], {
            "source_formulas_json": [],
        })


if __name__ == "__main__":
    unittest.main()
