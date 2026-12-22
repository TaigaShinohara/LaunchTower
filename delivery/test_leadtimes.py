import json
from datetime import date
from pathlib import Path
import tempfile
import unittest

from leadtimes import lead_times, DATA

TODAY = date(2026, 12, 2)


class LeadTimeTests(unittest.TestCase):
    def rows(self, platform, saved=None, today=TODAY):
        return {item["id"]: item for item in lead_times(platform, saved, today)}

    def test_play_personal_wait_is_verified_and_names_its_source(self):
        row = self.rows("android")["GOOGLE-PLAY-PERSONAL-CLOSED-TEST"]
        self.assertEqual("verified", row["state"])
        self.assertIn("12", row["message"])
        self.assertIn("14", row["message"])
        self.assertTrue(row["source_url"].startswith("https://support.google.com/"))
        self.assertTrue(row["message"].startswith("個人アカウントの場合"))

    def test_the_rows_people_read_are_written_in_japanese(self):
        for platform in ("android", "ios"):
            for row in self.rows(platform).values():
                for text in (row["title"], row["message"]):
                    # 英語の原文をそのまま出さない。製品名（Apple Developer Program など）は英字のままでよい。
                    self.assertRegex(text, "[\u3041-\u3096\u30a1-\u30fa]", row["id"])
                    self.assertNotRegex(text, r"\b(?:the|before|least|usually|confirmed)\b", row["id"])

    def test_an_entry_without_japanese_text_falls_back_to_its_own_text(self):
        entry = {"id": "X", "platform": "android", "applies_to": "any", "gate": "enrollment", "status": "verified",
                 "title": "t", "requirement": "r", "source_url": "https://example.com", "verified_on": "2026-12-01"}
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "lead.json"
            path.write_text(json.dumps({"lead_times": [entry, {**entry, "id": "Y", "title_ja": "題", "requirement_ja": "要件"}]}))
            rows = {row["id"]: row for row in lead_times("android", today=TODAY, path=path)}
        self.assertEqual(("t", True), (rows["X"]["title"], rows["X"]["message"].startswith("r（")))
        self.assertEqual(("題", True), (rows["Y"]["title"], rows["Y"]["message"].startswith("要件（")))

    def test_unverified_entries_state_no_number(self):
        rows = self.rows("android")
        self.assertEqual("unverified", rows["GOOGLE-PLAY-ORGANIZATION-ACCOUNT"]["state"])
        self.assertEqual("unverified", self.rows("ios")["APPLE-DEVELOPER-ENROLLMENT"]["state"])
        for item in (rows["GOOGLE-PLAY-ORGANIZATION-ACCOUNT"], self.rows("ios")["APPLE-DEVELOPER-ENROLLMENT"]):
            self.assertNotRegex(item["message"], r"\d")

    def test_observed_production_access_hides_the_play_wait_but_unknown_does_not(self):
        for value in ("granted", "not_required"):
            self.assertEqual({}, self.rows("android", {"production_access": {"value": value}}))
        self.assertIn("GOOGLE-PLAY-PERSONAL-CLOSED-TEST", self.rows("android", {"production_access": {"value": "unknown"}}))
        self.assertIn("GOOGLE-PLAY-PERSONAL-CLOSED-TEST", self.rows("android", {"production_access": {"value": "closed_test_required"}}))

    def test_old_reading_is_flagged_for_recheck(self):
        row = self.rows("android", today=date(2027, 7, 1))["GOOGLE-PLAY-PERSONAL-CLOSED-TEST"]
        self.assertEqual("stale", row["state"])

    def test_missing_or_broken_file_never_raises_or_invents_a_wait(self):
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "x.json"
            broken.write_text("{")
            for path in (Path(folder) / "none.json", broken):
                rows = lead_times("android", None, TODAY, path)
                self.assertEqual(["unverified"], [item["state"] for item in rows])

    def test_shipped_file_is_valid_json_with_one_entry_per_id(self):
        entries = json.loads(DATA.read_text())["lead_times"]
        self.assertEqual(len(entries), len({item["id"] for item in entries}))


if __name__ == "__main__":
    unittest.main()
