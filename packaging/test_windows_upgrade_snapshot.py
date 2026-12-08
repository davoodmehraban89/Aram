"""Pure snapshot contract tests; no Windows, app imports or customer data."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from windows_upgrade_snapshot import TABLES, snapshot


class SnapshotTests(unittest.TestCase):
    def test_read_only_stable_and_detects_data_or_source_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with closing(sqlite3.connect(root / "aram.db")) as db, db:
                for table in TABLES:
                    # Source files deliberately have no integer id column.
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


if __name__ == "__main__":
    unittest.main()
