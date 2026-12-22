import unittest

import audit_text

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


if __name__ == "__main__":
    unittest.main()
