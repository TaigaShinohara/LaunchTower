"""Do not infer consent from dependencies or let common corrections overwrite version answers."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import unittest

import intake
import launchtower as tower
import start


class DeclarationRevisionTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.repo = self.folder / "app"
        self.repo.mkdir()
        self.db = stack.enter_context(tower.database(self.folder))
        self.target = dict(platform="android", build_method="gradle", bundle="com.example.timer",
                           declarations={"ads": "no", "data": "local", "ai": "no"})
        self.profile = dict(id="timer", name="Timer", repo=str(self.repo), targets={"android": self.target})
        self.release = dict(id="timer/android/1/3/production", app="timer", platform="android", version="1",
                            build="3", track="production", regions=["JP"])
        tower.save_config(self.db, "profiles", self.profile)
        tower.save_config(self.db, "releases", self.release)

    def edit(self, answers=None, token=None):
        args = ["start", "--app", "timer", "--missing", "--review-declarations"]
        if answers:
            args.extend(["--answers-json", json.dumps(answers)])
        if token:
            args.extend(["--confirm-declarations", token])
        return tower.execute(self.folder, self.db, tower.parse(args))["start_missing"]

    def test_questions_keep_answer_distinct_from_sdk_evidence(self):
        before = {row["key"]: row for row in self.edit()["editable"]}
        self.assertIn("根拠にはなりません", before["ai"]["hint"])
        (self.repo / "build.gradle.kts").write_text('implementation("com.google.mlkit:genai-prompt:1.0")')
        after = {row["key"]: row for row in self.edit()["editable"]}
        self.assertIn("build.gradle.kts", after["ai"]["hint"])
        self.assertIn("候補「あり」", after["ai"]["hint"])
        self.assertEqual("no", after["ai"]["default"])
        self.assertEqual(self.profile, tower.fetch(self.db, "profiles", "timer"))
        report = tower.execute(self.folder, self.db, tower.parse(["intake", self.release["id"]]))["intake"]
        field = next(row for row in report["fields"] if row["key"] == "ai")
        self.assertIn("build.gradle.kts", field["evidence_hint"])
        self.assertEqual(("no", "no", False), (field["value"], field["common"], field["version_specific"]))

    def test_screen_keeps_the_sdk_hint_beside_the_question_without_setting_a_value(self):
        (self.repo / "build.gradle.kts").write_text('implementation("com.google.mlkit:genai-prompt:1.0")')
        values = {"repo": str(self.repo), "platforms": "android"}
        for key, _, items in start.ROUNDS:
            if key == "declare_data":
                break
            for item in items:
                values.setdefault(item["key"], start.PENDING)
        report = start.report({"answers": values, "reviewed": values["repo"]}, screen=True)
        self.assertNotIn("dependencies", report)
        question = next(row for row in report["round"]["questions"] if row["key"] == "data")
        self.assertIn("build.gradle.kts", question["hint"])
        self.assertNotIn("data", report["answers"])
        self.assertNotIn("default", question)

    def test_confirmation_covers_each_version_and_preserves_overrides(self):
        change = {"ads": "yes"}
        first = self.edit(change)["preview"]
        self.assertIn("提出前チェックリスト", first["impacts"][0])
        self.assertEqual(self.profile, tower.fetch(self.db, "profiles", "timer"))
        second = {**self.release, "id": "timer/android/2/4/production", "version": "2", "build": "4"}
        intake.save_answers(second, self.target, {"ads": "no"}, "today")
        tower.save_config(self.db, "releases", second)
        with self.assertRaises(ValueError):
            self.edit(change, first["confirmation"])
        review = self.edit(change)["preview"]
        self.assertIn("維持", review["impacts"][1])
        with self.assertRaises(ValueError):
            self.edit({"ai": "yes"}, review["confirmation"])
        saved = self.edit(change, review["confirmation"])
        self.assertIsNone(saved["preview"])
        target = tower.fetch(self.db, "profiles", "timer")["targets"]["android"]
        self.assertEqual("yes", target["declarations"]["ads"])
        self.assertEqual(second, tower.fetch(self.db, "releases", second["id"]))
        field = next(row for row in intake.checklist(second, target)["fields"] if row["key"] == "ads")
        self.assertEqual(("yes", "no", True), (field["common"], field["value"], field["version_specific"]))

    def test_review_refuses_non_declarations_unknowns_and_unanswered_keys(self):
        for change in ({"bundle": "example.changed"}, {"ads": "pending"}, {"age": "general"}, {"ads": "invalid"}):
            with self.assertRaises(ValueError):
                self.edit(change)
        self.assertEqual(self.profile, tower.fetch(self.db, "profiles", "timer"))

    def test_data_change_previews_dependent_fields(self):
        self.target["declarations"].update(data="transmitted", data_types="identifiers", tracking="no")
        result, changes = start.revise_declarations(self.profile, {"data": "local"})
        self.assertEqual(3, len(changes))
        self.assertNotIn("tracking", result["targets"]["android"]["declarations"])
        self.assertNotIn("data_types", result["targets"]["android"]["declarations"])
