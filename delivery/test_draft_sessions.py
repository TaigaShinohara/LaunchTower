import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import test_start
from launchtower import database


class DraftSessionTests(unittest.TestCase):
    start = test_start.StartTests.start
    answer_all = test_start.StartTests.answer_all

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name) / "app"
        self.repo.mkdir()
        self.folder = self.repo.parent / "workspace"
        for name in ("device_inventory", "guide.source_state"):
            mocked = patch("launchtower." + name, return_value=None)
            mocked.start()
            self.addCleanup(mocked.stop)

    def listed(self):
        import argparse
        from launchtower import execute
        with database(self.folder) as db:
            return execute(self.folder, db, argparse.Namespace(command="list")).get("start_drafts", [])

    def test_list_names_the_registrations_that_were_begun_and_not_finished(self):
        self.assertEqual([], self.listed())
        self.start(screen=True)
        self.assertEqual([], self.listed(), "opening the guide without an answer is not a draft")
        first = self.start({"repo": str(self.repo)}, screen=True)
        self.assertEqual([{"id": "", "title": "app", "repo": str(self.repo.resolve()), "active": True}], self.listed())
        self.start({"name": "Simple Timer"}, screen=True)
        self.assertEqual("Simple Timer", self.listed()[0]["title"])
        second = self.start(new_draft=True, screen=True)
        rows = self.listed()
        self.assertEqual([False], [row["active"] for row in rows], "the new, empty one is not listed")
        self.assertEqual(second["drafts"][0]["id"], rows[0]["id"])
        self.assertEqual("Simple Timer", rows[0]["title"])
        self.assertNotEqual(first["draft_revision"], second["draft_revision"])

    def test_list_reads_the_drafts_without_changing_them(self):
        self.start({"repo": str(self.repo)}, screen=True)
        with database(self.folder) as db:
            before = db.execute("SELECT id, data FROM settings ORDER BY id").fetchall()
        self.listed()
        with database(self.folder) as db:
            after = db.execute("SELECT id, data FROM settings ORDER BY id").fetchall()
        self.assertEqual([tuple(row) for row in before], [tuple(row) for row in after])

    def test_a_registered_app_leaves_no_draft_in_the_list(self):
        self.answer_all()
        self.start(finish=True)
        self.start(register=True)
        self.assertEqual([], self.listed())

    def test_screen_pace_survives_switch_and_old_window_cannot_write(self):
        self.assertTrue(self.start(screen=True)["quick"])
        a = self.start({"repo": str(self.repo)}, full=True, screen=True)
        self.assertFalse(self.start(screen=True)["quick"])
        b = self.start(new_draft=True, screen=True, revision=a["draft_revision"])
        self.assertTrue(b["quick"])
        other = self.repo.parent / "other"
        other.mkdir()
        self.start({"repo": str(other)}, screen=True, revision=b["draft_revision"])
        with self.assertRaisesRegex(ValueError, "再表示"):
            self.start({"name": "Wrong"}, screen=True, revision=a["draft_revision"])
        restored = self.start(screen=True, resume_draft=b["drafts"][0]["id"])
        self.assertFalse(restored["quick"])
        self.assertEqual(str(self.repo.resolve()), restored["repo_path"])
        self.assertEqual(str(other.resolve()), restored["drafts"][0]["repo"])
        self.assertNotEqual(a["draft_revision"], restored["draft_revision"])

    def test_reviewed_files_are_restored_and_later_edits_need_another_confirmation(self):
        self.answer_all()
        folder = Path(self.start(finish=True, screen=True)["folder"])
        self.assertEqual("files_ready", self.start(screen=True)["state"])
        path = folder / "release-android-production.json"
        release = json.loads(path.read_text())
        path.write_text(json.dumps({**release, "version": "2"}))
        changed = self.start(screen=True)
        self.assertIn("version", changed["file_changes"][0])
        for flag in ("finish", "register"):
            with self.assertRaisesRegex(ValueError, "confirm-files"):
                self.start(**{flag: True})
        path.write_text(json.dumps({**release, "version": "3"}))
        with self.assertRaisesRegex(ValueError, "confirm-files"):
            self.start(register=True, confirm_files=changed["file_token"])
        with database(self.folder) as db:
            self.assertEqual([], db.execute("SELECT id FROM profiles").fetchall())
        result = self.start(register=True, confirm_files=self.start(screen=True)["file_token"])
        self.assertIn("simple-timer/android/3/1/production", result["releases"])

    def test_duplicate_edited_release_ids_stop_before_any_registration(self):
        self.answer_all()
        root = Path(self.start(finish=True, screen=True)["folder"])
        (root / "release-android-closed.json").write_bytes((root / "release-android-production.json").read_bytes())
        review = self.start(screen=True)
        self.assertIn("production", str(review["file_changes"]))
        with self.assertRaisesRegex(ValueError, "重複"):
            self.start(register=True, confirm_files=review["file_token"])
        with database(self.folder) as db:
            self.assertEqual([], db.execute("SELECT id FROM profiles").fetchall())

    def test_conflict_identifies_previous_folder_and_id_can_be_changed(self):
        self.answer_all()
        self.start(finish=True)
        self.start(new_draft=True, screen=True)
        other = self.repo.parent / "other"
        other.mkdir()
        self.answer_all(repo=str(other))
        report = self.start(screen=True)
        self.assertIn(str(self.repo.resolve()), report["id_conflict"])
        renamed = self.start(screen=True, app_id="timer2")
        self.assertEqual("timer2", renamed["internal_id"])
        self.assertEqual(report["answers"]["bundle"], renamed["answers"]["bundle"])
        self.assertNotIn("id_conflict", renamed)

    def test_direct_folder_change_archives_before_defaults_and_id(self):
        self.answer_all()
        other = self.repo.parent / "other"
        other.mkdir()
        with patch("start.default_answers", return_value={}) as defaults:
            saved = self.start({"repo": str(other)}, screen=True, app_id="next", accept_defaults=True)
        self.assertNotIn("repo", defaults.call_args.args[0]["answers"])
        self.assertEqual({"repo": str(other.resolve()), "app_id": "next"}, saved["answers"])
        restored = self.start(screen=True, resume_draft=saved["drafts"][0]["id"])
        self.assertEqual("simple-timer", restored["internal_id"])
        self.assertEqual("Simple Timer", restored["answers"]["name"])
