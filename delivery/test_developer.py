import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import autopilot
import build_settings
import developer
import launchtower
import naming
import start as guide
from launchtower import database, execute
from registration import carry_registered


class DeveloperTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.folder, self.repo = root / "workspace", root / "app"
        for name, text in {
                "pubspec.yaml": "name: simple_timer\nversion: 1.2.0+7\ndependencies:\n  flutter:\n    sdk: flutter\n",
                "ios/Runner.xcodeproj/project.pbxproj": "SDKROOT = iphoneos;\nPRODUCT_BUNDLE_IDENTIFIER = com.example.timer;\n",
                "android/app/build.gradle": 'applicationId "com.example.timer"\n',
                "android/app/src/main/AndroidManifest.xml": '<manifest><application android:label="Timer"/></manifest>'}.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        # What this Mac has must not decide the result.
        for target, name, value in ((developer, "xcode", ""), (build_settings, "distribution_team", None)):
            patch = mock.patch.object(target, name, return_value=value)
            setattr(self, name, patch.start())
            self.addCleanup(patch.stop)

    def run_engine(self, **flags):
        with database(self.folder) as db:
            return execute(self.folder, db, argparse.Namespace(**flags))

    def developer(self, change=None, later=False):
        return self.run_engine(command="developer", later=later, asked=False, set_json=None if change is None else json.dumps(change))["developer"]

    def start(self, answers=None, **flags):
        return self.run_engine(command="start", answers_json=None if answers is None else json.dumps(answers),
                               **{"finish": False, "register": False, "screen": True, **flags})["start"]

    def settings(self):
        with database(self.folder) as db:
            return {row["id"]: row["data"] for row in db.execute("SELECT id, data FROM settings")}

    def add_profile(self, kind, name="other", repo="/nowhere"):
        profile = {"id": name, "name": name, "repo": str(repo), "targets": {"android": {"bundle": "com.example.timer", "play_account": kind}}}
        with database(self.folder) as db, db:
            db.execute("INSERT INTO profiles VALUES (?, ?)", (name, json.dumps(profile)))
        return profile

    def rows(self, report):
        return {row["key"]: row for row in report["proposal"]}

    def test_only_the_given_items_change_and_null_takes_one_out(self):
        self.assertIsNone(self.developer()["asked"])
        self.assertEqual({"developer_asked": False}, self.run_engine(command="developer", asked=True, later=False, set_json=None))
        self.developer({"apple_account": "have", "naming": {"rule": "domain", "base": "www.Example.com"}})
        report = self.developer({"play_account": "personal"})
        self.assertEqual("saved", report["asked"])
        self.assertEqual(["have", "personal"], [row["value"] for row in report["questions"]])
        self.assertEqual({"rule": "domain", "base": "example.com"}, report["naming"]["saved"])
        self.assertEqual("com.example.timer", report["naming"]["example"])
        report = self.developer({"apple_account": None, "naming": None})
        self.assertEqual([None, "personal"], [row["value"] for row in report["questions"]])
        self.assertIsNone(report["naming"]["saved"])

    def test_addresses_keys_and_unknown_items_are_refused_without_repeating_them(self):
        for change in ({"email": "person@example.com"}, {"naming": {"rule": "domain", "base": "person@example.com"}},
                       {"naming": {"rule": "github", "base": "-----BEGIN PRIVATE KEY-----"}},
                       {"naming": {"rule": "github", "base": "ghp-abcdef"}}, {"naming": {"rule": "domain"}},
                       {"naming": "example.com"}, {"play_account": "na"}, {"apple_account": ["have"]}, {}, []):
            with self.subTest(change=change), self.assertRaises(ValueError) as caught:
                self.developer(change)
            self.assertNotIn("person@", str(caught.exception))
            self.assertNotIn("BEGIN", str(caught.exception))
        self.assertNotIn(developer.ID, self.settings())

    def test_later_is_kept_once_and_never_over_a_saved_answer(self):
        self.assertEqual("later", self.developer(later=True)["asked"])
        self.developer({"play_account": "personal"})
        self.assertEqual("saved", self.developer(later=True)["asked"])

    def test_the_accounts_are_offered_with_their_source_and_not_asked(self):
        self.developer({"apple_account": "have", "play_account": "organization"})
        self.xcode.return_value = "Xcode 26.0"
        report = self.start({"repo": str(self.repo)})
        rows = self.rows(report)
        self.assertEqual(("have", "organization", "yes"), tuple(rows[key]["value"] for key in guide.ACCOUNT_FIELDS))
        self.assertEqual([developer.SOURCE], rows["play_account"]["evidence"])
        self.assertTrue(rows["play_account"]["settled"])
        self.assertNotIn("check", rows["play_account"])
        self.assertFalse({guide.FIELDS[key]["title"] for key in guide.ACCOUNT_FIELDS} & set(report["later"]))

    def test_without_settings_nothing_is_offered_and_it_is_asked(self):
        report = self.start({"repo": str(self.repo)})
        self.assertFalse(set(guide.ACCOUNT_FIELDS) & self.rows(report).keys())
        self.assertLessEqual({guide.FIELDS[key]["title"] for key in guide.ACCOUNT_FIELDS}, set(report["later"]))

    def test_a_folder_that_shows_nothing_keeps_its_rounds_and_fills_in_the_accounts(self):
        empty = self.repo.parent / "empty"
        empty.mkdir()
        self.developer({"apple_account": "have"})
        report = self.start({"repo": str(empty)}, quick=True)
        values = {"platforms": "ios", "app_source": "existing", "name": "Timer", "bundle": "org.example.timer", "framework": "ci",
                  "default_language": "ja", "locales": "ja", "sku": "timer", "price_type": "free", "purchases": "no", "app_type": "app",
                  "version": "1.0", "build": "1", "bundle_confirm": "yes"}
        for _ in range(20):
            self.assertEqual("in_progress", report["state"])
            questions = {row["key"]: row for row in report["round"]["questions"]}
            if "apple_account" in questions:
                break
            report = self.start({key: values[key] for key in questions})
        self.assertEqual("have", questions["apple_account"]["default"])
        self.assertIn(developer.SOURCE, questions["apple_account"]["notice"])

    def test_no_account_yet_is_asked_again(self):
        self.developer({"apple_account": "none", "play_account": "none"})
        report = self.start({"repo": str(self.repo)})
        self.assertFalse({"apple_account", "play_account"} & self.rows(report).keys())
        self.assertEqual(["none", "none"], [row["value"] for row in self.developer()["questions"]])

    def test_changing_the_settings_keeps_registered_apps_and_saved_answers(self):
        self.add_profile("organization")
        self.developer({"play_account": "personal"})
        report = self.start({"repo": str(self.repo)})
        self.start({"play_account": "organization"}, adopt_proposal=True, proposal_token=report["proposal_fingerprint"])
        with database(self.folder) as db:
            before = [tuple(row) for row in db.execute("SELECT * FROM profiles")]
        draft = self.settings()[guide.DRAFT_ID]
        self.developer({"play_account": "none", "apple_account": "have"})
        with database(self.folder) as db:
            self.assertEqual(before, [tuple(row) for row in db.execute("SELECT * FROM profiles")])
        self.assertEqual(draft, self.settings()[guide.DRAFT_ID])
        self.assertEqual("organization", self.start()["answers"]["play_account"])

    def test_a_proposal_shown_before_the_settings_changed_is_not_adopted(self):
        self.developer({"play_account": "personal"})
        token = self.start({"repo": str(self.repo)})["proposal_fingerprint"]
        self.developer({"play_account": "organization"})
        with self.assertRaises(guide.ProposalChanged):
            self.start(adopt_proposal=True, proposal_token=token)
        self.assertNotIn("play_account", json.loads(self.settings()[guide.DRAFT_ID])["answers"])

    def test_what_the_same_app_was_registered_with_wins_over_the_settings(self):
        self.add_profile("organization", repo=self.repo)
        self.developer({"play_account": "personal"})
        row = self.rows(self.start({"repo": str(self.repo)}))["play_account"]
        self.assertEqual(("organization", ["登録済みの「other」と同じ"]), (row["value"], row["evidence"]))

    def test_an_adopted_setting_is_not_an_answer_about_this_app(self):
        self.developer({"play_account": "personal"})
        token = self.start({"repo": str(self.repo)})["proposal_fingerprint"]
        self.start(adopt_proposal=True, proposal_token=token)
        draft = json.loads(self.settings()[guide.DRAFT_ID])
        self.assertIn("play_account", guide.defaulted(draft))
        target = {"bundle": "com.example.timer", "play_account": "personal"}
        old = {"targets": {"android": {**target, "play_account": "organization"}}}
        merged, kept = carry_registered(old, {"targets": {"android": target}}, guide.defaulted(draft))
        self.assertEqual("organization", merged["targets"]["android"]["play_account"])
        self.assertIn("android.play_account", kept)
        # An account made after this app was added: what was shown is what is registered.
        none = {"targets": {"android": {**target, "play_account": "none"}}}
        merged, _ = carry_registered(none, {"targets": {"android": target}}, guide.defaulted(draft))
        self.assertEqual("personal", merged["targets"]["android"]["play_account"])
        # Answered for this app: the answer wins.
        self.start({"play_account": "personal"})
        draft = json.loads(self.settings()[guide.DRAFT_ID])
        merged, _ = carry_registered(old, {"targets": {"android": target}}, guide.defaulted(draft))
        self.assertEqual("personal", merged["targets"]["android"]["play_account"])

    def test_go_and_the_screen_offer_the_same_accounts(self):
        self.developer({"apple_account": "have", "play_account": "organization"})
        self.xcode.return_value = "Xcode 26.0"
        screen = self.rows(self.start({"repo": str(self.repo)}))
        page = launchtower.run_parsed(launchtower.parse(["--workspace", str(self.folder), "go", str(self.repo)]))[1]["go"]
        sheet = {row["key"]: row for row in page["recommended"]}
        for key in guide.ACCOUNT_FIELDS:
            self.assertEqual((screen[key]["value"], screen[key]["evidence"]), (sheet[key]["value"], sheet[key]["evidence"]))

    def test_an_xcodebuild_that_does_not_run_is_not_an_xcode(self):
        mock.patch.stopall()
        with mock.patch.object(developer, "_found", ""), mock.patch.object(subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=1, stdout="")
            self.assertEqual("", developer.xcode())
            run.side_effect = FileNotFoundError
            self.assertEqual("", developer.xcode())
            run.side_effect, run.return_value = None, mock.Mock(returncode=0, stdout="Xcode 26.0\nBuild version 1A1\n")
            self.assertEqual("Xcode 26.0", developer.xcode())

    def test_the_usual_rule_fills_the_word_and_chooses_nothing(self):
        usual = {"rule": "github", "base": "hanako"}
        rows = {row["value"]: row for row in naming.rules("bundle", "dev.hana.timer", "dev.hana.timer", "timer", "someone", usual)}
        self.assertEqual("hanako", rows["github"]["base"]["value"])
        self.assertIn("someone", rows["github"]["note"])
        self.assertEqual(["keep"], [key for key, row in rows.items() if row.get("recommended")])
        rows = naming.rules("bundle", "com.example.timer", "com.example.timer", "timer", "", usual)
        self.assertEqual(["github"], [row["value"] for row in rows if row.get("recommended")])


if __name__ == "__main__":
    unittest.main()
