"""Regression checks for the registration guide, without touching any store or Git worktree."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import start


class RegistrationRevisionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.repo = str(self.root)
        self.draft = {"answers": {"repo": self.repo}, "quick": True}

    def completed(self, **changes):
        answers = dict(platforms="android", app_source="new", name="Timer", bundle="com.example.timer",
                       default_language="ja", locales="ja", app_type="app", price_type="free", purchases="no",
                       bundle_confirm="yes", framework="gradle", version="1.0", build="1", play_account="personal")
        return start.update(self.draft, {**answers, **changes})

    def test_review_binds_values_evidence_and_folder_and_adopts_the_checked_snapshot(self):
        row = {"value": "3", "evidence": ["build.gradle"], "partial": False}
        with patch.object(start.repo_hints, "find", return_value={"build": row}):
            report = start.report(self.draft, screen=True)
            fingerprint = report["proposal_fingerprint"]
            for change in ({"value": "4"}, {"evidence": ["other.gradle"]}):
                with patch.dict(row, change), self.assertRaises(start.ProposalChanged):
                    start.adopt(self.draft, {"name": "Timer"}, fingerprint)
            with self.assertRaises(start.ProposalChanged):
                start.adopt({"answers": {"repo": str(self.root.parent)}}, fingerprint=fingerprint)
            self.assertEqual({"repo": self.repo}, self.draft["answers"])
            with patch.object(start, "proposal", return_value=report["proposal"]) as read:
                saved = start.adopt(self.draft, {"build": "5"}, fingerprint)
                read.assert_called_once_with(self.draft, None)
                self.assertEqual("5", saved["answers"]["build"])

    def test_folder_switch_clears_manual_answers_and_does_not_mutate_original(self):
        original = start.choose_id(self.completed(age="general", data="local"), "first")
        original.update(reviewed=self.repo, adopted=["bundle"])
        other = self.root / "second"
        other.mkdir()
        updated = start.update(original, {"repo": str(other), "name": "Next"})
        self.assertEqual({"repo": str(other), "name": "Next"}, updated["answers"])
        self.assertNotIn("reviewed", updated)
        self.assertNotIn("adopted", updated)
        self.assertTrue(updated["quick"])
        self.assertEqual(original, start.update(original, {"repo": self.repo}))

    def test_repair_pending_price_and_negative_confirmation_without_assuming_yes_or_free(self):
        draft = self.completed(price_type=start.PENDING, bundle_confirm="no", sku="old")
        report = start.report(draft, screen=True)
        self.assertEqual("incomplete", report["state"])
        self.assertEqual(["bundle_confirm", "price_type"], report["repair_required"])
        defaults = {q["key"]: q["default"] for q in report["repair"]}
        self.assertEqual(("", "no"), (defaults["price_type"], defaults["bundle_confirm"]))
        self.assertNotIn("sku", defaults)
        self.assertNotIn("repo", defaults)
        fixed = start.update(draft, {"price_type": "free", "bundle_confirm": "yes"})
        ready = start.report(fixed, screen=True)
        self.assertEqual("ready", ready["state"])
        self.assertIn("name", [q["key"] for q in ready["repair"]])
        self.assertIn("bundle", [q["key"] for q in ready["confirmation"]])

    def test_repair_revalidated_answers_after_adding_store(self):
        draft = self.completed(name="T", locales="ja,es-419", bundle="com.example.simple_timer")
        both = start.update(draft, dict(platforms="android,ios", package_name="same", sku="timer",
                                        apple_account="have", mac="yes"))
        report = start.report(both, screen=True)
        self.assertEqual({"name", "locales", "bundle"}, set(report["repair_required"]))
        self.assertEqual(report["repair_required"], [q["key"] for q in report["repair"][:3]])

    def test_screen_splits_long_round_and_does_not_wait_for_source_check(self):
        draft = start.update(self.draft, dict(platforms="android,ios", app_source="new", name="Timer",
                                              bundle="com.example.timer", package_name="same"))
        with patch.object(start, "source_state", side_effect=AssertionError):
            first = start.report(draft, screen=True)
            self.assertIn("name", [q["key"] for q in first["repair"]])
            self.assertEqual(["default_language", "locales", "sku"], [q["key"] for q in first["round"]["questions"]])
            more = start.update(draft, dict(default_language="ja", locales="ja", sku="timer"))
            second = start.report(more, screen=True)
            self.assertEqual(["app_type", "price_type", "purchases"], [q["key"] for q in second["round"]["questions"]])

    def test_read_only_source_check_distinguishes_unborn_unreadable_and_unsent(self):
        for expected, responses in (
            ("no_commit", [(1, "")]),
            ("unknown", [(128, "")]),
            ("unknown", [(0, "head"), (0, "origin"), (128, "")]),
            ("unpushed", [(0, "head"), (0, "origin"), (0, ""), (0, "origin/main"), (0, "2")]),
        ):
            with patch.object(start, "git_output", side_effect=[(0, "true"), *responses]):
                result = start.source_state(self.repo)
                self.assertEqual(expected, result["state"])
                self.assertTrue(result["message"])
