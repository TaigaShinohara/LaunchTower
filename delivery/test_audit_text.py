import json
import pathlib
import re
import unittest

import audit_text

ROOT = pathlib.Path(__file__).resolve().parent.parent
ID = r"(?:APPLE|GOOGLE|ANDROID|BOTH|CHINA|FLUTTER|RN|IONIC|WEB)-[A-Z0-9.]+(?:-[A-Z0-9.]+)*"

GUARD = """== App Store Compliance Guard ==
Platforms. iOS=0 Android=1 Web=0

  [HIGH]     GOOGLE-MISSING-PRIVACY-POLICY  No privacy policy inside the app
      fix. Add a screen that opens the policy.
  [MEDIUM]   ANDROID-NEW-RULE-EXAMPLE  A rule this module has no name for
      fix. Read the rule.

== Regulatory Compliance Deadline Status ==
[HIGH] in 9 days. Indonesia. Government Regulation No. 17 of 2025 (mandatory 2026-12-31)
[CRITICAL] in 10 days. Alabama (USA State). Alabama HB 161 (mandatory 2027-01-01)
64 passed deadline(s) already carried by the playbook, not listed.

Summary. critical=0 high=1 medium=1
"""
LISTING = """== Metadata Audit ==
  [HIGH] BOTH-MISSING-REQUIRED-METADATA  (name, ja-JP)
      name is missing or empty
  [MEDIUM] GOOGLE-MISSING-CONTACT-EMAIL  (contact_email, ja-JP)
      no contact email found
Summary. critical=0 high=1 medium=1 low=0
"""


class AuditTextTests(unittest.TestCase):
    def test_the_findings_are_counted_and_named_in_japanese(self):
        lines = audit_text.summary(GUARD).split("\n")
        self.assertIn("1件あります（重大0件・高1件）", lines[0])
        self.assertIn("ほかに、確かめる指摘が1件あります（中1件・低0件）", lines[0])
        self.assertEqual("・［高］アプリの中に、プライバシーポリシーのリンクや本文が見つかりません　GOOGLE-MISSING-PRIVACY-POLICY", lines[1])
        # 名前のない指摘は、監査の言葉のまま出す。IDは必ず残す。
        self.assertEqual("・［中］A rule this module has no name for　ANDROID-NEW-RULE-EXAMPLE", lines[2])

    def test_the_deadline_calendar_is_counted_and_not_read_as_a_finding(self):
        text = audit_text.summary(GUARD)
        self.assertIn("規制の期限が2件挙がっています。このアプリに当てはまるとは限りません", text)
        self.assertNotIn("Indonesia", text)
        self.assertEqual(["GOOGLE-MISSING-PRIVACY-POLICY", "ANDROID-NEW-RULE-EXAMPLE"],
                         [row["id"] for row in audit_text.findings(GUARD)])

    def test_a_listing_finding_keeps_its_field_and_language(self):
        lines = audit_text.summary(LISTING).split("\n")
        self.assertEqual("・［高］必須の掲載欄が空です　(name, ja-JP)　BOTH-MISSING-REQUIRED-METADATA", lines[1])
        self.assertEqual("・［中］掲載情報に連絡先メールがありません　(contact_email, ja-JP)　GOOGLE-MISSING-CONTACT-EMAIL", lines[2])

    def test_a_long_list_is_cut_with_the_stopping_findings_first(self):
        many = "\n".join(f"  [LOW] BOTH-LISTING-WEAK  (field{n}, ja)" for n in range(9)) + "\n  [CRITICAL] GOOGLE-DATASAFETY-MISMATCH  x\n"
        lines = audit_text.summary(many).split("\n")
        self.assertTrue(lines[1].startswith("・［重大］"))
        self.assertEqual("・ほか2件", lines[-1])

    def test_output_without_a_finding_has_no_summary(self):
        for text in ("ソース監査を実行してください。", "", None, "Summary. critical=0 high=0 medium=0"):
            self.assertIsNone(audit_text.summary(text))

    def test_every_listed_pattern_has_a_japanese_name(self):
        patterns = json.loads((ROOT / "data" / "rejection-patterns.json").read_text(encoding="utf-8"))["patterns"]
        self.assertEqual([], [row["id"] for row in patterns if row["id"] not in audit_text.NAMES])

    def test_every_finding_the_audits_name_in_their_code_has_a_japanese_name(self):
        # 指摘の一覧にないIDも、監査は出す（マニフェストの中身の検査、確かめられなかったという知らせ）。
        guard = (ROOT / "agent-os" / "hooks" / "launchtower-guard.sh").read_text(encoding="utf-8")
        named = set(re.findall(r'\bfinding\s+(?:critical|high|medium|low)\s+"(' + ID + ')"', guard))
        self.assertGreater(len(named), 50)
        for script in ("validate-privacy-manifest.py", "metadata-audit.py"):
            found = set(re.findall('"(' + ID + ')"', (ROOT / "scripts" / script).read_text(encoding="utf-8")))
            self.assertTrue(found, script)
            named |= found
        self.assertEqual([], sorted(named - set(audit_text.NAMES)))

    def test_every_finding_of_the_guard_is_in_the_ledger(self):
        # 台帳にないIDは、アプリの問題ではなく、検査そのものの状態を知らせるものだけ。
        states = {"APPLE-MANIFEST-VALIDATOR-UNAVAILABLE", "FLUTTER-NO-IOS-RUNNER-FOUND", "GOOGLE-TARGET-API-UNCHECKED"}
        guard = (ROOT / "agent-os" / "hooks" / "launchtower-guard.sh").read_text(encoding="utf-8")
        named = set(re.findall(r'\bfinding\s+(?:critical|high|medium|low)\s+"(' + ID + ')"', guard))
        patterns = json.loads((ROOT / "data" / "rejection-patterns.json").read_text(encoding="utf-8"))["patterns"]
        self.assertEqual(states, named - {row["id"] for row in patterns})

    def test_a_placeholder_is_named_after_the_place_it_was_found(self):
        source = audit_text.summary("  [HIGH]     BOTH-PLACEHOLDER  Placeholder content (lorem ipsum) found in sources\n")
        self.assertIn("ソースに仮の文言が残っています　BOTH-PLACEHOLDER", source)
        listing = audit_text.summary("  [HIGH] BOTH-PLACEHOLDER  (description, ja)\n")
        self.assertIn("掲載文に仮の文言が残っています　(description, ja)　BOTH-PLACEHOLDER", listing)

    def test_a_name_does_not_claim_what_the_scan_cannot_see(self):
        self.assertIn("確かめてください", audit_text.NAMES["APPLE-2.3-AGE-RATING-2026"])
        self.assertNotIn("リンク", audit_text.NAMES["IONIC-UIWEBVIEW-DEPRECATED"])

    def test_a_name_is_one_japanese_line(self):
        for key, name in audit_text.NAMES.items():
            self.assertRegex(name, "[ぁ-んァ-ヶ一-龠]", key)
            self.assertNotIn("\n", name, key)
            self.assertFalse(name.endswith("。"), key)
            self.assertEqual(name, name.strip(), key)
            self.assertLessEqual(len(name), 70, key)
        self.assertEqual(len(audit_text.NAMES), len(set(audit_text.NAMES.values())))


if __name__ == "__main__":
    unittest.main()
