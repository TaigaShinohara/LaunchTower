from http.client import IncompleteRead
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import launchtower
from stores import Client, StoreError

ENGINE = Path(__file__).with_name("launchtower.py")


class ErrorReportTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def run_engine(self, *arguments):
        result = subprocess.run([sys.executable, "-B", ENGINE, "--workspace", self.folder / "state", *arguments],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 1, result.stderr)
        return json.loads(result.stdout)["error"]

    def test_broken_input_file_is_named_with_its_line(self):
        source = self.folder / "profile.json"
        source.write_text('{\n  "id": ,\n}')
        message = self.run_engine("register", str(source))
        self.assertIn("profile.json の2行目", message)

    def test_missing_input_file_is_named(self):
        self.assertIn("absent.json", self.run_engine("register", str(self.folder / "absent.json")))

    def test_corrupt_database_is_reported_and_kept(self):
        database = self.folder / "state" / "delivery.sqlite3"
        database.parent.mkdir()
        database.write_bytes(b"not a database" * 100)
        self.assertIn("壊れています", self.run_engine("list"))
        self.assertEqual(database.read_bytes(), b"not a database" * 100)

    # F10-06: one record that cannot be read is said as damage with the way back, not as a general error.
    def test_one_unreadable_record_is_reported_as_damage_with_the_way_back(self):
        import sqlite3
        repo = self.folder / "app"
        repo.mkdir()
        source = self.folder / "profile.json"
        source.write_text(json.dumps({"id": "sample", "name": "Sample", "repo": str(repo),
                                      "targets": {"ios": {"bundle": "dev.example.sample", "build_method": "xcode"}}}))
        result = subprocess.run([sys.executable, "-B", ENGINE, "--workspace", self.folder / "state", "register", str(source)],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        with sqlite3.connect(self.folder / "state" / "delivery.sqlite3") as db:  # a temporary ledger, damaged on purpose
            db.execute("INSERT INTO releases (id, data) VALUES ('sample/ios/1.0/1/production', '{not json')")
        for arguments in (("list",), ("status", "sample/ios/1.0/1/production")):
            message = self.run_engine(*arguments)
            self.assertIn("読めない記録があります", message, arguments)
            self.assertIn("ledger-backup --restore", message, arguments)

    # F10-07 / F10-10: a store ID that is not registered names the command that adds it.
    def test_a_missing_store_id_names_the_command_that_adds_it(self):
        from stores import Apple, Google
        import requirements
        for make in (lambda: Apple({"bundle": "dev.example.sample"}),
                     lambda: Google({"bundle": "dev.example.sample", "store_id": "dev.example.sample"})):
            with self.assertRaises(StoreError) as refused:
                make()
            self.assertIn("store-ids <アプリID>", str(refused.exception))
        with self.assertRaises(ValueError) as refused:
            requirements.console_source("https://appstoreconnect.apple.com/apps/1234567890/distribution",
                                        {"platform": "ios", "bundle": "dev.example.sample"}, app_required=True)
        self.assertIn("未登録", str(refused.exception))
        self.assertIn("store-ids", str(refused.exception))

    # F08-07: a key that was set up and is not found says where it is looked for (an app opened from Finder has no
    # terminal environment).
    def test_a_key_that_is_not_found_says_where_it_is_looked_for(self):
        import appleauth
        import preflight
        with mock.patch.dict("os.environ", {}, clear=True), mock.patch.object(appleauth, "find_key", return_value=None):
            row = preflight.auth_checks({"platform": "ios", "auth_env": "SAMPLE_STORE_KEY"}, {"platform": "ios", "track": "closed"})[0]
            self.assertEqual(row["outcome"], "credential_unavailable")
            self.assertIn("FinderやDockから開いたとき", row["message"])
            with self.assertRaises(StoreError) as refused:
                Client("https://api.appstoreconnect.apple.com", {"platform": "ios", "auth_env": "SAMPLE_STORE_KEY"}).token
            self.assertIn(appleauth.LAUNCH_ENV_NOTE, str(refused.exception))

    # F10-08 / F10-11: every command says what it does, and a wait outside the range is refused in words.
    def test_every_command_has_a_line_of_help_and_a_wait_outside_the_range_is_refused_in_words(self):
        import cli_parser
        parser = cli_parser.build_parser() if hasattr(cli_parser, "build_parser") else launchtower.build_parser()
        commands = next(action for action in parser._actions if getattr(action, "choices", None) and "submit" in action.choices)
        listed = {action.dest: action.help for action in commands._choices_actions}
        for name in ("check", "build", "prepare", "status", "store-status", "submit", "publish", "verify-publication",
                     "attest", "qa", "capture", "review-draft", "draft", "upload-build", "move-app"):
            self.assertTrue(listed.get(name), name)
        self.assertIn("確認値", commands.choices["submit"].format_help())
        message = self.run_engine("go", str(self.folder), "--wait", "500")
        self.assertIn("0から120分", message)

    # F11-01: an approval step is called an approval; 「本人確認」 stays the store's own procedure.
    def test_an_approval_step_is_not_called_identity_verification(self):
        import workflow
        self.assertEqual("本番公開の承認", workflow.publish_approval("sample/ios/1.0/1/production")["title"])

    # P3-C: a rejection known only from the screen does not offer --fixed as the way on (it would be refused).
    def test_a_rejection_read_on_the_screen_names_the_way_on_that_works(self):
        import workflow
        screen = workflow.rejection_step("sample/ios/1.0/1/production", "REJECTED", None)
        self.assertEqual(("review_feedback", "blocked"), (screen["code"], screen["state"]))
        self.assertIn("record-store-state sample/ios/1.0/1/production release --value in_review", screen["resume_when"])
        self.assertIn("--store", screen["resume_when"].split("--fixed")[0])
        withdrawn = workflow.rejection_step("sample/ios/1.0/1/production", "DEVELOPER_REJECTED", {"review": {"stage": "withdrawn"}})
        self.assertIn("同じコマンドの --fixed", withdrawn["resume_when"])

    def test_unexpected_exception_still_returns_json_without_its_text(self):
        argv = ["launchtower.py", "--workspace", str(self.folder), "list"]
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(launchtower, "execute", side_effect=RuntimeError("secret-value")), \
                mock.patch("sys.stdout") as out, mock.patch("sys.stderr") as err:
            self.assertEqual(launchtower.main(), 1)
        printed = "".join(call.args[0] for stream in (out, err) for call in stream.write.call_args_list)
        self.assertIn("RuntimeError", printed)
        self.assertNotIn("secret-value", printed)

    def test_cut_off_response_to_a_write_is_an_unknown_outcome(self):
        client = Client.__new__(Client)
        client.minter, client._token, client.base = None, "t", "https://example.invalid"
        client.opener = mock.Mock()
        client.opener.open.side_effect = IncompleteRead(b"")
        with self.assertRaises(StoreError) as caught:
            client.request("/v1/apps", "POST", {})
        self.assertIn("再照会", str(caught.exception))
        self.assertTrue(caught.exception.uncertain)


if __name__ == "__main__":
    unittest.main()
