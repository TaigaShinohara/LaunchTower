"""The words a step carries to the screen: what to do next, and an audit's output read in Japanese."""
import unittest

import autopilot
import journey
import test_audit_text
import workflow

RELEASE = {"id": "app/android/1.2/7/production", "app": "app", "platform": "android", "version": "1.2", "build": "7",
           "track": "production", "first": True, "publication": "manual"}


def steps(*checks):
    state = {"checks": [{"name": name, "state": state, "message": message} for name, state, message in checks], "regions": ["JP"]}
    return {row["code"]: row for row in workflow.production_steps(RELEASE, state, {})}


class StepWordTests(unittest.TestCase):
    def test_a_step_says_what_to_do_and_names_no_command(self):
        found = steps(("account", "pending", "アプリ登録、契約、アカウント権限と対象ストアIDの照合"),
                      ("store_regions", "pending", "ストアの配信地域が未確認です。"))
        self.assertIn("ストアの管理画面で", found["account"]["resume_when"])
        self.assertNotIn("根拠を対象版で確認する", found["account"]["resume_when"])
        # 個別の文がない項目は、これまでの言い方のまま。
        self.assertEqual("ストアの配信地域との差分の根拠を対象版で確認する。", found["store_regions"]["resume_when"])
        for name, text in workflow.WHAT_TO_DO.items():
            self.assertIn(name, workflow.CHECK_LABELS)
            self.assertNotRegex(text, r"[`<>]|--|\bgo\b|attest|resume", name)

    def test_an_audit_step_leads_with_japanese_and_keeps_the_output(self):
        found = steps(("source", "blocked", test_audit_text.GUARD), ("metadata", "blocked", test_audit_text.LISTING),
                      ("build_preflight", "pending", "配布設定の点検を実行してください。"))
        source = found["source"]
        self.assertTrue(source["reason"].startswith("提出の前に、直すか当てはまらないと確かめる指摘が1件あります"))
        self.assertEqual(test_audit_text.GUARD, source["output"])
        self.assertIn("必須の掲載欄が空です", found["metadata"]["reason"])
        # 指摘のない文（まだ実行していない、など）はそのまま出し、output は付けない。
        self.assertEqual("配布設定の点検を実行してください。", found["build_preflight"]["reason"])
        self.assertNotIn("output", found["build_preflight"])
        # エージェント向けの一行は、これまでどおり監査の出力から作る。
        self.assertEqual("GOOGLE-MISSING-PRIVACY-POLICY No privacy policy inside the app",
                         autopilot.short("source", source.get("output") or source["reason"]))

    def test_the_test_phase_says_the_same_about_what_stands_before_it(self):
        state = {"checks": [{"name": "account", "state": "pending", "message": "アプリ登録を照合してください。"},
                            {"name": "source", "state": "blocked", "message": test_audit_text.GUARD}]}
        rows = {row["code"]: row for row in workflow.test_prerequisites(RELEASE, state, [{"code": "distribution"}], [])}
        self.assertEqual(workflow.WHAT_TO_DO["account"], rows["account"]["resume_when"])
        self.assertNotIn("output", rows["account"])
        self.assertTrue(rows["source"]["reason"].startswith("提出の前に"))
        self.assertEqual(test_audit_text.GUARD, rows["source"]["output"])

    def test_the_assistant_only_gets_open_code_issues_and_the_report_stays_intact(self):
        rows = [{"severity": "high", "id": "OLD-ISSUE", "title": "Resolved", "resolution": {}},
                {"severity": "critical", "id": "MANUAL-DEMO-ACCOUNT-FAILED", "title": "Manual"},
                {"severity": "high", "id": "OPEN-ISSUE", "title": "Missing policy"}]
        check = {"name": "source", "state": "blocked", "message": test_audit_text.GUARD,
                 "audit_complete": True, "findings": rows}
        tasks = workflow.production_steps(RELEASE, {"checks": [check], "regions": ["JP"]}, {})
        following = journey.journey("production", tasks, workflow.NON_GATING, False)["next"]
        self.assertEqual(test_audit_text.GUARD, following["output"])
        self.assertIn("手動確認で問題あり", following["reason"])
        self.assertNotIn("OLD-ISSUE", following["reason"])
        self.assertEqual("OPEN-ISSUE Missing policy", autopilot.step_reason(following))
        rows.pop()
        tasks = workflow.production_steps(RELEASE, {"checks": [check], "regions": ["JP"]}, {})
        following = journey.journey("production", tasks, workflow.NON_GATING, False)["next"]
        self.assertIsNone(autopilot.request(following, RELEASE, {}, "App"))
        self.assertEqual("owner", following["owner"])

    def test_manual_check_leads_with_the_problem_and_says_when_to_copy_the_template(self):
        rows = [{"severity": "high", "id": "MANUAL-READINESS-STALE", "title": "Date"},
                {"severity": "critical", "id": "MANUAL-DEMO-ACCOUNT-FAILED", "title": "Login"}]
        check = {"name": "source", "state": "blocked", "message": "report", "audit_complete": True, "findings": rows}
        def current():
            return workflow.production_steps(RELEASE, {"checks": [check], "regions": ["JP"]}, {})[0]
        step = current()
        self.assertIn("ログイン", step["reason"].splitlines()[0])
        self.assertIn("ほか1件", step["reason"].splitlines()[0])
        self.assertNotIn("コピー", step["resume_when"])
        rows[:] = [{"severity": "critical", "id": "MANUAL-READINESS-MISSING", "title": "Missing"}]
        step = current()
        self.assertEqual("owner", step["owner"])
        self.assertIn("ひな形", step["resume_when"])
        self.assertIn(".app-review-readiness.json", step["resume_when"])
        self.assertEqual("report", step["output"])

    def test_the_next_step_keeps_the_output_for_the_text_handed_to_an_assistant(self):
        found = steps(("source", "blocked", test_audit_text.GUARD))
        following = journey.journey("production", [found["source"]], workflow.NON_GATING, False)["next"]
        self.assertEqual("source", following["code"])
        self.assertEqual(test_audit_text.GUARD, following["output"])
        target = {"platform": "android", "bundle": "com.example.app", "locales": ["ja-JP"]}
        ask = autopilot.request(following, RELEASE, target, "App", "/tmp/app")
        self.assertIn("止まっている理由: GOOGLE-MISSING-PRIVACY-POLICY No privacy policy inside the app", ask["text"])


if __name__ == "__main__":
    unittest.main()
