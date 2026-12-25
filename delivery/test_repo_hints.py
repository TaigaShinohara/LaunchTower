import argparse
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import repo_hints
from launchtower import database, execute


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def flutter_app(root):
    write(root, "pubspec.yaml", "name: simple_timer\nversion: 1.2.0+7\ndependencies:\n  flutter:\n    sdk: flutter\n"
                                "  google_mobile_ads: ^5.0.0\n  firebase_analytics: ^11.0.0\n")
    write(root, "android/app/build.gradle.kts", 'android {\n  defaultConfig {\n    applicationId = "com.example.simple_timer"\n  }\n}\n')
    write(root, "android/app/src/main/AndroidManifest.xml",
          '<manifest>\n  <application\n      android:label="@string/app_name">\n  </application>\n</manifest>\n')
    write(root, "android/app/src/main/res/values/strings.xml", '<resources><string name="app_name">Simple Timer</string></resources>')
    write(root, "ios/Runner.xcodeproj/project.pbxproj",
          "SDKROOT = iphoneos;\nPRODUCT_BUNDLE_IDENTIFIER = com.example.simpleTimer;\n"
          "PRODUCT_BUNDLE_IDENTIFIER = com.example.simpleTimer.RunnerTests;\n")
    write(root, "lib/l10n/app_en.arb", "{}")
    write(root, "lib/l10n/app_ja.arb", "{}")
    # 依存物と例のアプリは読まない。
    write(root, "example/android/app/build.gradle", 'applicationId "com.example.other"\n')
    write(root, "Tests/QA/Info.plist", "<key>CFBundleDisplayName</key><string>QA Sandbox</string>")


def mac_app(root):
    write(root, "App.xcodeproj/project.pbxproj",
          'SDKROOT = macosx;\nPRODUCT_BUNDLE_IDENTIFIER = "com.example.notes";\n'
          'PRODUCT_BUNDLE_IDENTIFIER = "com.example.notes.widget";\nMARKETING_VERSION = 2.0;\n'
          'CURRENT_PROJECT_VERSION = 3;\nINFOPLIST_KEY_CFBundleDisplayName = "Example Notes";\n')
    (root / "App/ja.lproj").mkdir(parents=True)


class FindTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name)

    def values(self):
        return {key: item["value"] for key, item in repo_hints.find(self.repo).items()}

    def test_default_android_strings_written_in_japanese_recommend_japanese(self):
        write(self.repo, "app/build.gradle.kts", 'android {\n  defaultConfig {\n    applicationId = "com.example.reader"\n  }\n}\n')
        write(self.repo, "app/src/main/AndroidManifest.xml", "<manifest><application/></manifest>")
        write(self.repo, "app/src/main/res/values/strings.xml",
              '<resources><string name="scan">読み取りを始める</string></resources>')
        found = repo_hints.find(self.repo)
        self.assertEqual(("ja", "ja"), (found["default_language"]["value"], found["locales"]["value"]))
        self.assertIn("app/src/main/res/values/strings.xml", found["default_language"]["evidence"][0])
        self.assertIn("かな", found["default_language"]["evidence"][0])

    def test_default_android_strings_without_kana_name_no_language(self):
        write(self.repo, "app/build.gradle.kts", 'android {\n  defaultConfig {\n    applicationId = "com.example.reader"\n  }\n}\n')
        write(self.repo, "app/src/main/AndroidManifest.xml", "<manifest><application/></manifest>")
        # かなは属性やコメントにあっても数えない。漢字だけでは日本語と決められない。
        write(self.repo, "app/src/main/res/values/strings.xml",
              '<resources><!-- ボタン --><string name="scan" tools:ignore="かな">Start 開始</string></resources>')
        found = repo_hints.find(self.repo)
        self.assertNotIn("default_language", found)
        self.assertEqual("", found.get("locales", {}).get("value", ""))

    def test_a_flutter_app_gives_its_ids_name_version_and_languages(self):
        flutter_app(self.repo)
        found = self.values()
        self.assertEqual(
            {"platforms": "android,ios", "framework": "flutter", "name": "Simple Timer",
             "bundle": "com.example.simpleTimer", "sku": "com.example.simpleTimer", "package_name": "com.example.simple_timer",
             "version": "1.2.0", "build": "7", "locales": "ja,en", "default_language": "ja", "ads": "yes",
             "data": "transmitted", "data_types": "identifiers,usage"},
            found)
        self.assertTrue(repo_hints.find(self.repo)["data_types"]["partial"])

    def test_a_mac_project_leaves_out_the_extension_and_what_it_does_not_show(self):
        mac_app(self.repo)
        found = self.values()
        self.assertEqual(("macos", "xcode", "com.example.notes", "Example Notes", "2.0", "3", "ja"),
                         tuple(found[key] for key in ("platforms", "framework", "bundle", "name", "version", "build", "locales")))
        self.assertFalse({"ads", "data", "purchases", "package_name", "app_type", "price_type"} & set(found))

    def test_a_build_variable_is_never_recommended_as_the_name(self):
        write(self.repo, "ios/Runner.xcodeproj/project.pbxproj",
              "SDKROOT = iphoneos;\nPRODUCT_BUNDLE_IDENTIFIER = com.example.timer;\n")
        write(self.repo, "ios/Runner/Info.plist", "<key>CFBundleDisplayName</key><string>$(PRODUCT_NAME)</string>")
        write(self.repo, "android/app/build.gradle", 'applicationId "com.example.timer"\n')
        write(self.repo, "android/app/src/main/AndroidManifest.xml",
              '<manifest><application android:label="${appLabel}"></application></manifest>')
        self.assertNotIn("name", self.values())
        # A literal name found further on is still taken.
        write(self.repo, "ios/Runner.xcodeproj/project.pbxproj",
              "SDKROOT = iphoneos;\nPRODUCT_BUNDLE_IDENTIFIER = com.example.timer;\nINFOPLIST_KEY_CFBundleDisplayName = \"Timer\";\n")
        self.assertEqual("Timer", self.values()["name"])

    def test_values_that_disagree_are_not_recommended(self):
        write(self.repo, "a/build.gradle", 'applicationId "com.example.one"\n')
        write(self.repo, "b/build.gradle", 'applicationId "com.example.two"\n')
        write(self.repo, "a/src/main/AndroidManifest.xml", "<manifest/>")
        self.assertNotIn("bundle", self.values())

    def test_an_empty_or_missing_folder_recommends_nothing(self):
        self.assertEqual({}, repo_hints.find(self.repo))
        self.assertEqual({}, repo_hints.find(self.repo / "missing"))

    def test_linked_files_are_not_read(self):
        outside = self.repo / "outside"
        write(outside, "pubspec.yaml", "version: 9.9.9+9\n")
        app = self.repo / "app"
        write(app, "android/app/src/main/AndroidManifest.xml", "<manifest/>")
        (app / "pubspec.yaml").symlink_to(outside / "pubspec.yaml")
        self.assertNotIn("version", repo_hints.find(app))


class TestTargetTests(unittest.TestCase):
    """F03-03: an app whose own ID ends in "test" is the app, not a test target."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name)

    def project(self, *ids):
        write(self.repo, "App.xcodeproj/project.pbxproj", "SDKROOT = iphoneos;\n" + "".join(
            f"PRODUCT_BUNDLE_IDENTIFIER = {value};\n" for value in ids) + 'INFOPLIST_KEY_CFBundleDisplayName = "Photo Contest";\n')
        return {key: item["value"] for key, item in repo_hints.find(self.repo).items()}

    def test_an_app_id_ending_in_test_is_recommended_and_not_its_extension(self):
        found = self.project("com.example.photocontest", "com.example.photocontest.widget")
        self.assertEqual(("com.example.photocontest", "com.example.photocontest"), (found["bundle"], found["sku"]))

    def test_an_app_id_ending_in_test_alone_is_recommended(self):
        self.assertEqual("com.example.speedtest", self.project("com.example.speedtest")["bundle"])

    def test_the_test_targets_xcode_names_are_left_out(self):
        for ids in (("com.example.App", "com.example.AppTests", "com.example.AppUITests"),
                    ("com.example.app", "com.example.app.tests", "com.example.app-uitests"),
                    ("com.example.latest", "com.example.latestTests")):
            self.assertEqual(ids[0], self.project(*ids)["bundle"], ids)


class ProposalTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.folder, self.repo = root / "workspace", root / "app"
        flutter_app(self.repo)
        patcher = patch("launchtower.device_inventory", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def start(self, answers=None, **flags):
        args = argparse.Namespace(command="start", answers_json=None if answers is None else json.dumps(answers),
                                  **{"finish": False, "register": False, **flags})
        with database(self.folder) as db:
            return execute(self.folder, db, args)["start"]

    def test_recommendations_are_shown_with_their_evidence_and_nothing_is_saved_yet(self):
        report = self.start({"repo": str(self.repo)})
        self.assertEqual(("review", None), (report["state"], report["round"]))
        rows = {row["key"]: row for row in report["proposal"]}
        self.assertEqual(("com.example.simpleTimer", ["ios/Runner.xcodeproj/project.pbxproj"]),
                         (rows["bundle"]["value"], rows["bundle"]["evidence"]))
        self.assertEqual("android,ios", rows["platforms"]["value"])
        self.assertEqual("ja,en-US", rows["locales"]["value"])
        self.assertEqual("easy", rows["distribution"]["value"])
        self.assertNotIn("data_types", rows)
        self.assertIn("無料か有料か", report["later"])
        self.assertEqual({"repo"}, set(self.start()["answers"]))

    def test_what_is_asked_next_is_counted_for_the_recommended_stores_and_the_short_way(self):
        import start as guide
        root = self.repo.parent
        for name, quick in (("mac-full", False), ("mac-quick", True)):
            repo = root / name
            mac_app(repo)
            self.folder = root / ("workspace-" + name)
            report = self.start({"repo": str(repo)}, screen=True, **({"quick": True} if quick else {"full": True}))
            self.assertEqual(("review", "macos"), (report["state"], next(row["value"] for row in report["proposal"] if row["key"] == "platforms")))
            later = report["later"]
            for play_only in ("Google Playの開発者アカウント", "アプリかゲームか", "Androidのパッケージ名"):
                self.assertNotIn(play_only, later)
            self.assertIn("無料か有料か", later)
            self.assertIn("採用した場合", report["later_note"])
            if quick:
                # 短縮では、追加の前に聞く回だけ。後回しの回は deferred に、選んだストアの分だけ出る。
                self.assertNotIn(guide.FIELDS["data"]["title"], later)
                self.assertNotIn(guide.FIELDS["tester_plan"]["title"], later)
                self.assertIn("App Storeのカテゴリと著作権表示", report["deferred"])
                asked = []
                state = self.start(screen=True, adopt_proposal=True, proposal_token=report["proposal_fingerprint"])
                while state["state"] == "in_progress":
                    keys = [item["key"] for item in state["round"]["questions"]]
                    asked += [guide.FIELDS[key]["title"] for key in keys]
                    state = self.start({key: "pending" for key in keys}, screen=True)
                self.assertEqual(sorted(later), sorted(asked), "the list is exactly what is then asked")
            else:
                self.assertIn(guide.FIELDS["data"]["title"], later)
                self.assertEqual([], report["deferred"])

    def test_the_screen_report_leaves_out_what_the_app_does_not_show(self):
        report = self.start({"repo": str(self.repo)}, screen=True)
        self.assertEqual(("review", [], None, None), (report["state"], report["procedures"], report["source"], report["pages"]))
        self.assertFalse({"environment", "suggestions", "dependencies"} & set(report))
        self.assertLessEqual({"suggestions", "dependencies"}, set(self.start()))

    def test_a_language_one_store_does_not_list_leaves_the_others_recommended(self):
        write(self.repo, "lib/l10n/app_xx.arb", "{}")
        rows = {row["key"]: row for row in self.start({"repo": str(self.repo)})["proposal"]}
        self.assertEqual("ja,en-US", rows["locales"]["value"])

    def test_accepting_saves_them_with_the_persons_changes_and_asks_only_the_rest(self):
        self.start({"repo": str(self.repo)})
        report = self.start({"name": "かんたんタイマー"}, adopt_proposal=True)
        answers = report["answers"]
        self.assertEqual(("かんたんタイマー", "com.example.simpleTimer", "com.example.simple_timer", "1.2.0"),
                         tuple(answers[key] for key in ("name", "bundle", "package_name", "version")))
        self.assertEqual(("in_progress", "basics"), (report["state"], report["round"]["key"]))
        self.assertEqual(["app_type", "price_type", "purchases"], [q["key"] for q in report["round"]["questions"]])
        self.assertNotIn("data_types", answers)

    def test_a_list_declaration_is_filled_in_but_still_asked(self):
        self.start({"repo": str(self.repo)})
        self.start(adopt_proposal=True)
        report = self.start({"price_type": "free", "purchases": "no", "app_type": "app", "bundle_confirm": "yes",
                             "pages_connect": "later", "pages_status": "planned", "contact_public": "pending",
                             "listing_copy": "later", "tester_plan": "self", "tester_emails": "later",
                             "apple_account": "have", "play_account": "personal", "mac": "no", "age": "general"})
        self.assertEqual("declare_detail", report["round"]["key"])
        question = {q["key"]: q for q in report["round"]["questions"]}["data_types"]
        self.assertEqual("identifiers,usage", question["default"])
        self.assertIn(repo_hints.PARTIAL_NOTE, question["hint"])
        # Accepting the defaults never saves what was found as the whole list: the person still answers it.
        saved = self.start(accept_defaults=True)
        self.assertNotIn("data_types", saved["answers"])
        self.assertIn("data_types", [q["key"] for q in saved["round"]["questions"]])

    # F03-02・F03-08: 読めたのに推奨できなかった値は、理由つきで見せる。採用の照合には入れない。
    def test_a_value_that_was_read_and_cannot_be_recommended_is_shown_with_the_reason(self):
        write(self.repo, "pubspec.yaml", "name: simple_timer\nversion: 1.2.0+2100000001\ndependencies:\n  flutter:\n    sdk: flutter\n")
        for code in ("fr", "de"):
            write(self.repo, f"lib/l10n/app_{code}.arb", "{}")
        report = self.start({"repo": str(self.repo)})
        rows = {row["key"]: row for row in report["proposal"]}
        self.assertNotIn("build", rows)
        self.assertEqual("ja,en-US,de-DE", rows["locales"]["value"])
        dropped = {row["key"]: row for row in report["proposal_dropped"]}
        self.assertEqual(("ビルド番号", "2100000001"), (dropped["build"]["title"], dropped["build"]["value"]))
        self.assertIn("2100000000 以下の整数", dropped["build"]["reason"])
        self.assertEqual("fr", dropped["locales"]["value"])
        self.assertIn("fr-CA・fr-FR", dropped["locales"]["reason"])
        self.assertEqual(["lib/l10n/app_fr.arb"], dropped["locales"]["evidence"])
        self.assertEqual(report["proposal_fingerprint"],
                         __import__("start").proposal_fingerprint({"answers": report["answers"]}, report["proposal"]))
        adopted = self.start(adopt_proposal=True, proposal_token=report["proposal_fingerprint"])
        self.assertNotIn("build", adopted["answers"])

    def test_a_ten_digit_version_code_is_recommended(self):
        write(self.repo, "pubspec.yaml", "name: simple_timer\nversion: 1.2.0+2026122401\ndependencies:\n  flutter:\n    sdk: flutter\n")
        report = self.start({"repo": str(self.repo)})
        self.assertEqual("2026122401", {row["key"]: row["value"] for row in report["proposal"]}["build"])
        self.assertEqual([], report["proposal_dropped"])

    def test_another_folder_drops_what_was_taken_from_the_first(self):
        self.start({"repo": str(self.repo)})
        self.start(adopt_proposal=True)
        other = self.repo.parent / "notes"
        mac_app(other)
        report = self.start({"repo": str(other)})
        self.assertEqual({"repo"}, set(report["answers"]))
        self.assertEqual("review", report["state"])

    def test_accepting_needs_a_folder_and_cannot_change_it(self):
        with self.assertRaises(ValueError):
            self.start(adopt_proposal=True)
        self.start({"repo": str(self.repo)})
        with self.assertRaises(ValueError):
            self.start({"repo": str(self.repo)}, adopt_proposal=True)


if __name__ == "__main__":
    unittest.main()
