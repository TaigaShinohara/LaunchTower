"""What the person sees before submitting or publishing. No store calls."""
import unittest

from approval import approved_sections, packet_sections


class ApprovalGuidance(unittest.TestCase):
    def packet(self, *, action="submit", first=False, mode="manual", managed=None,
               track="production", platform="android", checks=()):
        release = {"track": track, "platform": platform, "version": "1", "build": "2",
                   "first": first, "publication": mode}
        state = {"app": "Example", "store": "Store", "images": [],
                 "draft_settings": {"managed_publishing": managed},
                 "checks": [{"name": "artifact", "state": "pass"}, *checks]}
        return packet_sections(release, {"bundle": "example.app", "locales": []}, state, {}, action, "digest")

    def effect(self, **options):
        return next(row["value"] for section in self.packet(**options) if section["id"] == "store"
                    for row in section["rows"] if row["label"] == "操作")

    def test_play_update_uses_the_actual_reading_and_explains_scope(self):
        for managed, expected in ((True, "本人が公開"), (False, "自動公開"), (None, "確認期限切れ")):
            for mode in ("automatic", "manual"):
                with self.subTest(managed=managed, mode=mode):
                    text = self.effect(managed=managed, mode=mode)
                    self.assertIn(expected, text)
                    self.assertIn("Publishing overview", text)
                    self.assertIn("未送信の変更", text)
                    self.assertEqual("24時間" in text, mode == "manual")
        self.assertEqual(approved_sections(self.packet(managed=True)), approved_sections(self.packet(managed=False)))

    def test_first_release_is_distinct_from_test_publish_and_apple(self):
        first = self.effect(first=True)
        self.assertIn("初回", first)
        self.assertIn("自動公開される可能性", first)
        self.assertNotIn("24時間", first)
        self.assertNotIn("審査に提出", self.effect(action="publish"))
        self.assertNotIn("製品版の更新", self.effect(track="internal"))
        self.assertNotIn("Publishing overview", self.effect(platform="ios"))

    def test_review_does_not_hide_outstanding_checks(self):
        checks = [{"name": "metadata", "state": "stale"},
                  {"name": "source", "state": "not_checked"},
                  {"name": "store_regions", "state": "blocked", "message": "予定外: JP"},
                  {"name": "qa", "state": "not_checked", "category": "unverified_risk", "message": "未実施"},
                  {"name": "testers", "state": "pending", "category": "decision"},
                  {"name": "publication", "state": "pending"}]
        for action, label in (("submit", "提出前"), ("publish", "公開前")):
            result = next(item for item in self.packet(action=action, checks=checks) if item["id"] == "checks")
            self.assertIn(label, result["title"])
            rows = {row["label"]: row["value"] for row in result["rows"]}
            self.assertIn("必須・再検査", rows["掲載原稿"])
            self.assertIn("必須・再検査", rows["ソース監査"])
            self.assertIn(label + "に必須", rows["ストアの配信地域との差分"])
            self.assertIn("予定外: JP", rows["ストアの配信地域との差分"])
            self.assertIn("任意", rows["登録済みQA"])
            self.assertIn("任意", rows["テスターの人数方針とアドレス"])
            self.assertNotIn("公開確認", rows)
