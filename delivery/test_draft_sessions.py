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
        self.assertEqual([{"id": "", "title": "app", "repo": str(self.repo.resolve()), "active": True,
                           "draft_revision": first["draft_revision"]}], self.listed())
        self.start({"name": "Simple Timer"}, screen=True)
        self.assertEqual("Simple Timer", self.listed()[0]["title"])
        second = self.start(new_draft=True, screen=True)
        rows = self.listed()
        self.assertEqual([False], [row["active"] for row in rows], "the new, empty one is not listed")
        self.assertEqual(second["drafts"][0]["id"], rows[0]["id"])
        self.assertEqual("Simple Timer", rows[0]["title"])
        self.assertNotEqual(first["draft_revision"], second["draft_revision"])

    def test_opening_a_stale_active_row_does_not_show_another_draft(self):
        self.start({"repo": str(self.repo)}, screen=True)
        revision = self.listed()[0]["draft_revision"]
        self.assertEqual(self.start(screen=True, revision=revision)["draft_revision"], revision)
        self.start(new_draft=True, screen=True)
        with self.assertRaisesRegex(ValueError, "途中の回答が変わりました"):
            self.start(screen=True, revision=revision)
        self.assertFalse(self.listed()[0]["active"])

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

    # F02-02・F03-10
    def test_a_folder_that_was_only_chosen_is_not_set_aside_when_another_is_chosen(self):
        other = self.repo.parent / "other"
        other.mkdir()
        self.start({"repo": str(self.repo)}, screen=True)
        for folder in (other, self.repo, other):
            report = self.start({"repo": str(folder)}, screen=True)
            self.assertEqual([], report["drafts"])
            self.assertNotIn("resumed_note", report)
        self.assertEqual([str(other.resolve())], [row["repo"] for row in self.listed()])

    def test_going_back_to_a_folder_resumes_its_answers_instead_of_a_second_draft(self):
        other = self.repo.parent / "other"
        other.mkdir()
        self.start({"repo": str(self.repo)}, screen=True)
        self.start({"name": "Simple Timer"}, screen=True)
        away = self.start({"repo": str(other)}, screen=True)
        self.assertEqual(["Simple Timer"], [row["title"] for row in away["drafts"]])
        self.assertEqual({"repo"}, set(away["answers"]))
        back = self.start({"repo": str(self.repo)}, screen=True, revision=away["draft_revision"])
        self.assertEqual("Simple Timer", back["answers"]["name"])
        self.assertIn("Simple Timer", back["resumed_note"])
        self.assertEqual([], back["drafts"], "the other folder was only chosen, and this one is in use again")
        self.assertEqual([True], [row["active"] for row in self.listed()])
        # 「新しく追加」で始めたときは、同じフォルダでも別のアプリとして始められる。
        fresh = self.start(new_draft=True, screen=True)
        again = self.start({"repo": str(self.repo)}, screen=True, revision=fresh["draft_revision"])
        self.assertEqual({"repo"}, set(again["answers"]))
        self.assertEqual(["Simple Timer"], [row["title"] for row in again["drafts"]])

    def parsed(self, *argv):
        import launchtower
        return launchtower.run_parsed(launchtower.parse(["--workspace", str(self.folder), "start", *argv]))

    def test_a_set_aside_draft_is_discarded_only_after_it_was_shown_and_confirmed(self):
        self.answer_all()
        self.start(finish=True)
        self.start(register=True)
        wrong = self.repo.parent / "Projects"
        wrong.mkdir()
        self.start({"repo": str(wrong)}, screen=True)
        kept = self.repo.parent / "kept"
        kept.mkdir()
        self.start(new_draft=True, screen=True)
        self.start({"repo": str(kept)}, screen=True)
        current = self.start(new_draft=True, screen=True)
        ids = {row["title"]: row["id"] for row in current["drafts"]}
        self.assertEqual({"Projects", "kept"}, set(ids))
        with database(self.folder) as db:
            before = db.execute("SELECT id, data FROM settings ORDER BY id").fetchall()
            profiles = db.execute("SELECT id, data FROM profiles ORDER BY id").fetchall()
        # まず消す対象を見せるだけで、何も変えない。
        shown = self.start(screen=True, discard_draft=ids["Projects"], revision=current["draft_revision"])
        self.assertEqual(("confirm_required", ids["Projects"], "Projects", str(wrong.resolve())),
                         tuple(shown["discard"][key] for key in ("state", "id", "title", "repo")))
        self.assertIn("元に戻せません", shown["discard"]["message"])
        with database(self.folder) as db:
            self.assertEqual([tuple(row) for row in before],
                             [tuple(row) for row in db.execute("SELECT id, data FROM settings ORDER BY id").fetchall()])
        # 確かめの値が違う、古い画面から、ほかの操作と一緒、は断る。
        with self.assertRaisesRegex(ValueError, "同じID"):
            self.start(screen=True, discard_draft=ids["Projects"], confirm_discard=ids["kept"])
        with self.assertRaisesRegex(ValueError, "同じID"):
            self.start(screen=True, confirm_discard=ids["Projects"])
        with self.assertRaisesRegex(ValueError, "再表示"):
            self.start(screen=True, discard_draft=ids["Projects"], confirm_discard=ids["Projects"], revision="stale")
        with self.assertRaisesRegex(ValueError, "一緒には使えません"):
            self.start({"name": "X"}, screen=True, discard_draft=ids["Projects"], confirm_discard=ids["Projects"])
        self.assertEqual({"Projects", "kept"}, {row["title"] for row in self.listed()})
        done = self.start(screen=True, discard_draft=ids["Projects"], confirm_discard=ids["Projects"],
                          revision=current["draft_revision"])
        self.assertEqual(("discarded", "Projects"), (done["discard"]["state"], done["discard"]["title"]))
        self.assertEqual(["kept"], [row["title"] for row in done["drafts"]])
        self.assertEqual(["kept"], [row["title"] for row in self.listed()])
        self.assertTrue(wrong.is_dir())
        with database(self.folder) as db:
            self.assertEqual([tuple(row) for row in profiles],
                             [tuple(row) for row in db.execute("SELECT id, data FROM profiles ORDER BY id").fetchall()])
        # 消した後のIDも、もともと無いIDも、同じ文で断る。残した回答は今までどおり再開できる。
        for gone in (ids["Projects"], "", "missing"):
            with self.assertRaisesRegex(ValueError, "選び直し"):
                self.start(screen=True, discard_draft=gone, confirm_discard=gone)
        self.assertEqual(str(kept.resolve()), self.start(screen=True, resume_draft=ids["kept"])["repo_path"])

    def test_the_answers_in_use_and_written_files_are_not_discarded(self):
        self.answer_all()
        folder = Path(self.start(finish=True, screen=True)["folder"])
        active = self.listed()
        self.assertEqual([("", True)], [(row["id"], row["active"]) for row in active])
        with self.assertRaisesRegex(ValueError, "選び直し"):
            self.start(screen=True, discard_draft="", confirm_discard="")
        moved = self.start(new_draft=True, screen=True)
        identifier = moved["drafts"][0]["id"]
        shown = self.start(screen=True, discard_draft=identifier)
        self.assertEqual(str(folder), shown["discard"]["files"])
        self.assertIn("設定ファイル", shown["discard"]["message"])
        self.start(screen=True, discard_draft=identifier, confirm_discard=identifier)
        self.assertTrue((folder / "profile.json").is_file(), "no file is deleted")
        self.assertEqual([], self.listed())

    def test_the_command_line_takes_the_two_discard_flags_and_says_the_kind_of_an_error(self):
        self.start({"repo": str(self.repo)}, screen=True)
        # フォルダを選んだだけの回答は控えないので、控えに残るよう1つ答えておく。
        self.start({"name": "Simple Timer"}, screen=True)
        other = self.repo.parent / "other"
        other.mkdir()
        self.start({"repo": str(other)}, screen=True)
        code, shown = self.parsed("--screen")
        identifier = shown["start"]["drafts"][0]["id"]
        code, plan = self.parsed("--discard-draft", identifier)
        self.assertEqual((0, "confirm_required"), (code, plan["start"]["discard"]["state"]))
        code, done = self.parsed("--discard-draft", identifier, "--confirm-discard", identifier)
        self.assertEqual((0, "discarded", []), (code, done["start"]["discard"]["state"], done["start"]["drafts"]))
        # 入力の誤りと、画面が古いことを、応答の種別で見分けられる。
        code, refused = self.parsed("--screen", "--answers-json", json.dumps({"platforms": "ios", "bundle": "bad_id"}))
        self.assertEqual((1, "input"), (code, refused["error_kind"]))
        self.assertIn("Bundle ID", refused["error"], "the message still says what to fix")
        code, stale = self.parsed("--screen", "--revision", "stale", "--answers-json", json.dumps({"name": "Timer"}))
        self.assertEqual((1, "draft_changed"), (code, stale["error_kind"]))
        code, gone = self.parsed("--screen", "--resume-draft", identifier)
        self.assertEqual((1, "draft_changed"), (code, gone["error_kind"]))
        code, token = self.parsed("--adopt-proposal", "--proposal-token", "stale")
        self.assertEqual((1, "proposal_changed"), (code, token["error_kind"]))
        self.answer_all()
        folder = Path(self.start(finish=True, screen=True)["folder"])
        path = folder / "release-android-production.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "version": "2"}))
        code, files = self.parsed("--register")
        self.assertEqual((1, "files_changed"), (code, files["error_kind"]), files["error"])
        # start 以外のコマンドの応答は変えない。
        import launchtower
        code, other_command = launchtower.run_parsed(launchtower.parse(["--workspace", str(self.folder), "status", "missing/ios/1/1/production"]))
        self.assertEqual(1, code)
        self.assertNotIn("error_kind", other_command)
