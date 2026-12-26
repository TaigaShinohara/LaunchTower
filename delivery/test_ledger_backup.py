"""The ledger's own backups: made after a command has answered, checked before they get a name, and restored only on a
confirmation, with the replaced ledger kept."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import ledger_backup
import launchtower
from launchtower import database, save_config
from workspace_location import LEDGER

NOW = datetime(2026, 12, 24, 3, 0, tzinfo=timezone.utc)


def nobody(paths):
    return []


class LedgerBackupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.home = self.folder / ledger_backup.FOLDER
        self.save("first")

    def save(self, name):
        with database(self.folder) as db:
            save_config(db, "profiles", {"id": name})

    def names(self, path=None):
        with closing(sqlite3.connect(path or self.folder / LEDGER)) as db:
            return [row[0] for row in db.execute("SELECT id FROM profiles ORDER BY id")]

    def damage(self):
        for end in ledger_backup.SIDECARS:
            (self.folder / (LEDGER + end)).unlink(missing_ok=True)
        (self.folder / LEDGER).write_bytes(b"not a ledger any more" * 400)

    def test_a_backup_holds_what_is_still_in_the_write_ahead_log(self):
        with database(self.folder) as db:
            save_config(db, "profiles", {"id": "second"})
            self.assertGreater((self.folder / (LEDGER + "-wal")).stat().st_size, 0)
            made = ledger_backup.create(self.folder)
        self.assertEqual(self.names(made), ["first", "second"])
        self.assertEqual(made.stat().st_mode & 0o777, 0o600)
        self.assertEqual([item.name for item in self.home.iterdir() if "partial" in item.name], [])

    def test_one_backup_a_day_and_only_after_a_change(self):
        ledger_backup.create_if_due(self.folder)
        ledger_backup.create_if_due(self.folder)
        self.assertEqual(len(ledger_backup.backups(self.folder)), 1)
        made = ledger_backup.moment(ledger_backup.backups(self.folder)[0])
        later = made + timedelta(days=2)
        old = (made - timedelta(hours=1)).timestamp()
        for name in (LEDGER, LEDGER + "-wal"):
            if (self.folder / name).exists():
                os.utime(self.folder / name, (old, old))
        self.assertFalse(ledger_backup.due(self.folder, later))
        os.utime(self.folder / LEDGER, (later.timestamp(), later.timestamp()))
        self.assertTrue(ledger_backup.due(self.folder, later))

    def test_the_newest_five_and_one_for_each_recent_week_stay(self):
        for days in range(60, -1, -1):
            ledger_backup.create(self.folder, now=NOW - timedelta(days=days))
        kept = [(NOW - ledger_backup.moment(path)).days for path in ledger_backup.backups(self.folder)]
        self.assertEqual(kept[:5], [0, 1, 2, 3, 4])
        self.assertLessEqual(len(kept), 5 + ledger_backup.KEEP_WEEKS + 1)
        self.assertGreaterEqual(max(kept), 21)
        self.assertLessEqual(max(kept), 28)

    def test_a_damaged_ledger_never_becomes_a_backup_and_is_reported(self):
        good = ledger_backup.create(self.folder, now=NOW - timedelta(days=2))
        self.damage()
        ledger_backup.create_if_due(self.folder)
        self.assertEqual(ledger_backup.backups(self.folder), [good])
        self.assertIn("台帳を読めません", ledger_backup.warning(self.folder))

    def test_a_row_that_is_not_json_is_not_backed_up_over_the_good_ones(self):
        good = ledger_backup.create(self.folder, now=NOW)
        with database(self.folder) as db, db:
            db.execute("UPDATE profiles SET data='{\"id\": \"fir'")
        with self.assertRaisesRegex(ledger_backup.BackupProblem, "profiles"):
            ledger_backup.create(self.folder)
        self.assertEqual(ledger_backup.backups(self.folder), [good])

    def test_an_empty_ledger_is_not_backed_up(self):
        with database(self.folder) as db, db:
            db.execute("DELETE FROM profiles")
        ledger_backup.create_if_due(self.folder)
        self.assertEqual(ledger_backup.backups(self.folder), [])

    def test_a_full_disk_is_reported_by_list_until_a_backup_works(self):
        usage = type("Usage", (), {"free": 0})()
        with patch.object(ledger_backup.shutil, "disk_usage", return_value=usage):
            ledger_backup.create_if_due(self.folder)
        code, listed = launchtower.run_parsed(launchtower.parse(["--workspace", str(self.folder), "list"]))
        self.assertEqual(code, 0)
        self.assertIn("空き容量", listed["ledger_warning"])
        ledger_backup.create(self.folder)
        _, listed = launchtower.run_parsed(launchtower.parse(["--workspace", str(self.folder), "list"]))
        self.assertNotIn("ledger_warning", listed)

    # P3-I: what a restore replaced is listed apart, and a wrong confirmation is said.
    def test_the_replaced_ledger_is_listed_apart_and_a_wrong_confirmation_is_said(self):
        made = ledger_backup.create(self.folder)
        self.assertNotIn("replaced", ledger_backup.describe(self.folder))
        plan = ledger_backup.restore(self.folder, made.name, "another-name", holders_of=nobody)
        self.assertEqual(plan["state"], "confirm_required")
        self.assertIn("何も変えていません", plan["message"])
        self.assertNotIn("何も変えていません", ledger_backup.restore(self.folder, made.name, holders_of=nobody)["message"])
        ledger_backup.restore(self.folder, made.name, made.name, holders_of=nobody)
        listed = ledger_backup.describe(self.folder)
        self.assertEqual(1, len(listed["replaced"]))
        self.assertTrue(listed["replaced"][0].startswith("replaced-"))
        self.assertNotIn(listed["replaced"][0], [item["name"] for item in listed["backups"]])

    def test_restore_changes_nothing_without_the_confirmation(self):
        made = ledger_backup.create(self.folder)
        self.save("second")
        plan = ledger_backup.restore(self.folder, made.name, holders_of=nobody)
        self.assertEqual(plan["state"], "confirm_required")
        self.assertEqual(self.names(), ["first", "second"])

    def test_restore_brings_a_damaged_ledger_back_and_keeps_the_damaged_file(self):
        made = ledger_backup.create(self.folder)
        self.damage()
        code, failed = launchtower.run_parsed(launchtower.parse(["--workspace", str(self.folder), "list"]))
        self.assertEqual(code, 1)
        self.assertIn("ledger-backup --restore", failed["error"])
        done = ledger_backup.restore(self.folder, made.name, made.name, holders_of=nobody)
        self.assertEqual(done["state"], "restored")
        self.assertEqual(self.names(), ["first"])
        self.assertTrue((Path(done["replaced"]) / LEDGER).read_bytes().startswith(b"not a ledger"))
        self.assertTrue(made.is_file())

    def test_restore_does_not_replay_the_replaced_ledgers_log(self):
        made = ledger_backup.create(self.folder)
        with closing(sqlite3.connect(self.folder / LEDGER)) as hold:
            hold.execute("SELECT 1 FROM profiles").fetchall()
            self.save("second")
            self.assertTrue((self.folder / (LEDGER + "-wal")).stat().st_size)
            done = ledger_backup.restore(self.folder, made.name, made.name, holders_of=nobody)
        self.assertEqual(self.names(), ["first"])
        self.assertEqual(self.names(Path(done["replaced"]) / LEDGER), ["first", "second"])

    def test_restore_refuses_while_the_ledger_is_in_use_or_the_backup_is_damaged(self):
        made = ledger_backup.create(self.folder)
        with self.assertRaisesRegex(ledger_backup.BackupProblem, "終了"):
            ledger_backup.restore(self.folder, made.name, made.name, holders_of=lambda paths: [1])
        made.write_bytes(b"x" * 5000)
        with self.assertRaisesRegex(ledger_backup.BackupProblem, "使えません"):
            ledger_backup.restore(self.folder, made.name, made.name, holders_of=nobody)
        with self.assertRaisesRegex(ledger_backup.BackupProblem, "ありません"):
            ledger_backup.restore(self.folder, "../" + LEDGER, "../" + LEDGER, holders_of=nobody)
        self.assertEqual(self.names(), ["first"])

    def test_the_worker_and_the_command_line_back_up_after_answering(self):
        script = Path(launchtower.__file__)
        for worker in (True, False):
            with self.subTest(worker=worker), tempfile.TemporaryDirectory() as folder:
                with database(Path(folder)) as db:
                    save_config(db, "settings", {"id": "x"})
                argv = [sys.executable, str(script), "--workspace", folder, "worker" if worker else "list"]
                ran = subprocess.run(argv, input=json.dumps({"args": ["list"]}) + "\n", text=True, capture_output=True, timeout=60)
                self.assertEqual(json.loads(ran.stdout.splitlines()[-1])["releases"], [])
                self.assertEqual(len(ledger_backup.backups(folder)), 1)

    def test_a_process_killed_while_writing_loses_nothing_that_was_saved(self):
        """The writer reports each save after its commit and is killed without warning. Every reported save is there."""
        code = ("import sys; from pathlib import Path; from launchtower import database, save_config\n"
                "with database(Path(sys.argv[1])) as db:\n"
                "    for n in range(100000):\n"
                "        save_config(db, 'releases', {'id': f'r{n:06d}', 'note': 'x' * 3000})\n"
                "        print(n, flush=True)\n")
        for stop in (1, 7, 40):
            with subprocess.Popen([sys.executable, "-c", code, str(self.folder)], stdout=subprocess.PIPE, text=True,
                                  cwd=Path(launchtower.__file__).parent) as writer:
                last = [int(writer.stdout.readline()) for _ in range(stop)][-1]
                writer.kill()
            with database(self.folder) as db:
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchall()[0][0], "ok")
                saved = {row["id"] for row in db.execute("SELECT id FROM releases")}
            self.assertLessEqual({f"r{n:06d}" for n in range(last + 1)}, saved)

    def test_a_file_is_replaced_whole_or_not_at_all(self):
        path = self.folder / "profile.json"
        path.write_text("before")
        with patch.object(launchtower.os, "replace", side_effect=OSError("disk")), self.assertRaises(OSError):
            launchtower.replace_file(path, "after")
        self.assertEqual(path.read_text(), "before")
        self.assertEqual([item.name for item in self.folder.iterdir() if "partial" in item.name], [])
        launchtower.replace_file(path, "after")
        self.assertEqual(path.read_text(), "after")


if __name__ == "__main__":
    unittest.main()
