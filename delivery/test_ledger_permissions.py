import os
import stat
import tempfile
import unittest
from pathlib import Path

from launchtower import database


def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


class LedgerPermissionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "workspace"
        self.addCleanup(os.umask, os.umask(0o022))

    def files(self):
        return sorted(self.folder.glob("delivery.sqlite3*"))

    def test_a_new_ledger_and_its_side_files_are_readable_by_the_owner_alone(self):
        with database(self.folder) as db:
            with db:
                db.execute("INSERT INTO settings(id,data) VALUES ('x','{}')")
            files = self.files()
            self.assertGreater(len(files), 1)
            self.assertEqual({path.name: 0o600 for path in files}, {path.name: mode(path) for path in files})

    def test_an_existing_ledger_is_tightened_and_keeps_its_records(self):
        with database(self.folder) as db, db:
            db.execute("INSERT INTO settings(id,data) VALUES ('x','{}')")
        ledger = self.folder / "delivery.sqlite3"
        ledger.chmod(0o644)
        with database(self.folder) as db:
            self.assertEqual("{}", db.execute("SELECT data FROM settings WHERE id='x'").fetchone()["data"])
        self.assertEqual(0o600, mode(ledger))


if __name__ == "__main__":
    unittest.main()
