import argparse
import json
from pathlib import Path
import tempfile
import unittest

import naming
import question_guide
import start as guide
from launchtower import database, execute
from registration import carry_registered


class NamingRuleTests(unittest.TestCase):
    def test_each_rule_gives_the_usual_shape(self):
        self.assertEqual("com.example.timer", naming.identifier("domain", "www.Example.com", "Timer"))
        self.assertEqual("com.my-shop.timer", naming.identifier("domain", "my-shop.com", "timer"))
        self.assertEqual("com.my_shop.timer", naming.identifier("domain", "my-shop.com", "timer", android=True))
        self.assertEqual("io.github.hana-ko.timer", naming.identifier("github", "hana-ko", "timer"))
        self.assertEqual("apps.hanako.timer", naming.identifier("nickname", "hanako", "timer"))

    def test_a_refused_word_is_explained_and_not_repeated(self):
        for rule, base in (("domain", "person@example.com"), ("domain", "https://example.com/"), ("domain", "example"),
                           ("github", "-a"), ("nickname", "花子"), ("nickname", "1a"), ("other", "a")):
            with self.subTest(rule=rule, base=base), self.assertRaises(ValueError) as caught:
                naming.identifier(rule, base, "timer")
            self.assertNotIn(base + "」", str(caught.exception))
            self.assertNotIn("@", str(caught.exception))
        for app in ("", "タイマー", "123"):
            with self.subTest(app=app), self.assertRaises(ValueError):
                naming.identifier("domain", "example.com", app)

    def test_the_app_part_is_never_a_word_that_names_no_app(self):
        self.assertEqual("timer", naming.app_part("com.example.timer", "Other"))
        self.assertEqual("simpletimer", naming.app_part("com.example.app", "Simple Timer"))
        self.assertEqual("", naming.app_part("com.example.ios", "よるの1まい"))
        self.assertEqual("", naming.app_part("", ""))

    def test_an_id_is_described_without_saying_who_owns_the_domain(self):
        self.assertEqual("見本のID", naming.describe("com.example.timer")[0])
        self.assertEqual("GitHubの名前から", naming.describe("io.github.hanako.timer")[0])
        self.assertEqual("ニックネームから", naming.describe("apps.hanako.timer")[0])
        rule, meaning = naming.describe("dev.storegatetest.timer")
        self.assertEqual("ドメインを逆にした形", rule)
        self.assertIn("storegatetest.dev", meaning)
        self.assertIn("確認していません", meaning)
        self.assertEqual("決まった形なし", naming.describe("timer.main")[0])

    def test_the_id_in_the_source_stays_first_and_a_sample_is_not_recommended(self):
        own = naming.rules("bundle", "dev.storegatetest.timer", "dev.storegatetest.timer", "timer")
        self.assertEqual(("keep", True), (own[0]["value"], own[0]["recommended"]))
        sample = {row["value"]: row for row in naming.rules("bundle", "com.example.timer", "com.example.timer", "timer", "hanako")}
        self.assertFalse(sample["keep"]["recommended"])
        self.assertTrue(sample["domain"]["recommended"])
        self.assertEqual(("", "hanako"), (sample["domain"]["base"]["value"], sample["github"]["base"]["value"]))


class GuideWordTests(unittest.TestCase):
    def test_every_question_has_short_words_and_a_risky_one_says_what_to_check(self):
        asked = {item["key"] for _, _, items in guide.ROUNDS for item in items}
        self.assertEqual(asked, set(question_guide.GUIDE))
        for key, words in question_guide.GUIDE.items():
            self.assertLessEqual(len(words["brief"]), 70, key)
            self.assertNotIn("`", words["brief"] + words.get("check", ""), key)
        # Cannot be taken back, costs money, is public or is a declaration: never a mark alone.
        for key in ("bundle", "package_name", "sku", "price_type", "purchases", "base_price", "base_territory", "products",
                    "distribution", "contact_public", "encryption", *guide.APP_DECLARATIONS):
            self.assertTrue(question_guide.GUIDE[key].get("check"), key)
        for key in ("bundle", "package_name", "sku", "price_type", "purchases", *guide.APP_DECLARATIONS):
            self.assertNotIn("recommend", question_guide.GUIDE[key], key)

    def test_a_recommended_answer_is_one_the_question_takes(self):
        for key, words in question_guide.GUIDE.items():
            if words.get("recommend", "found") != "found":
                self.assertIn(words["recommend"], [option["value"] for option in guide.FIELDS[key]["options"]], key)

    def test_a_google_play_warning_is_not_shown_for_the_app_store_alone(self):
        item = guide.FIELDS["price_type"]
        self.assertIn("Google Play", question_guide.shown(item, ["ios", "android"])["check"])
        self.assertNotIn("Google Play", question_guide.shown(item, ["ios"])["check"])

    def test_what_comes_next_is_short_and_shows_no_command(self):
        values = {"platforms": "ios,android", "name": "Simple Timer", "bundle": "com.example.timer", "price_type": "free",
                  "framework": "flutter", "purchases": "yes"}
        found = guide.outlook(values, guide.notes(values, 4))
        self.assertTrue(found["person"] and found["agent"])
        for line in (*found["notes"], *found["person"], *found["agent"]):
            self.assertTrue(line["title"])
            self.assertNotIn("`", line["title"] + line["text"])
        self.assertEqual(len(found["person"]), len({line["title"] for line in found["person"]}))
        self.assertNotIn("有料に変更できません", json.dumps(found["notes"], ensure_ascii=False))


    def test_every_store_step_has_a_plain_title(self):
        import itertools
        from unittest import mock
        import pages
        choices = {"platforms": ("ios", "android", "ios,android"), "play_account": ("none", "personal", "organization"),
                   "price_type": ("free", "paid"), "contact_public": ("pending", "no"), "listing_copy": ("draft", "later"),
                   "pages_place": ("later", "github_pages", "own"), "pages_connect": ("gh_login", "browser", "existing_auth", "later", None),
                   "tester_plan": ("self", None)}
        base = {"name": "Timer", "bundle": "com.example.timer", "purchases": "yes", "app_access": "required", "apple_account": "none",
                "contact_private": "no"}
        signals = {"gh_installed": False, "github_remote": False}
        with mock.patch.object(pages, "connection_signals", return_value=signals):
            for picked in itertools.product(*choices.values()):
                values = {**base, **{key: value for key, value in zip(choices, picked) if value is not None}}
                for step in guide.procedures(values):
                    title = question_guide.step_title(step["text"])
                    self.assertIsNotNone(title, step["text"])
                    self.assertLessEqual(len(title), 40, title)
                    self.assertNotIn("`", title)


class NamingDraftTests(unittest.TestCase):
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
        self.report = self.start({"repo": str(self.repo)}, screen=True)["start"]

    def start(self, answers=None, **flags):
        args = argparse.Namespace(command="start", answers_json=None if answers is None else json.dumps(answers),
                                  **{"finish": False, "register": False, **flags})
        with database(self.folder) as db:
            return execute(self.folder, db, args)

    def test_the_review_says_the_rule_and_keeps_the_read_id(self):
        rows = {row["key"]: row for row in self.report["proposal"]}
        self.assertEqual("com.example.timer", rows["bundle"]["value"])
        self.assertEqual("見本のID", rows["bundle"]["naming"]["rule"])
        self.assertTrue(rows["bundle"]["irreversible"] and rows["bundle"]["check"])
        self.assertNotIn("recommend", rows["bundle"])
        self.assertEqual("flutter", rows["framework"]["recommend"])
        self.assertEqual(["Launch Towerの既定（Bundle IDと同じ）"], rows["sku"]["evidence"])
        self.assertTrue(rows["sku"]["naming"]["follows"])

    def test_a_rule_shows_every_value_that_changes_and_saves_nothing(self):
        before = self.start()["start"]["answers"]
        found = self.start(name_ids="github", name_base="hana-ko")["id_names"]
        # The SKU is shown as a change and is not an answer: it follows the Bundle ID when that is saved.
        self.assertEqual({"bundle": "io.github.hana-ko.timer", "package_name": "io.github.hana_ko.timer"}, found["answers"])
        self.assertEqual(["bundle", "package_name", "sku"], [row["key"] for row in found["changes"]])
        self.assertTrue(any("別のアプリ" in note for note in found["notes"]))
        self.assertEqual(before, self.start()["start"]["answers"])
        saved = self.start(found["answers"], adopt_proposal=True)["start"]["answers"]
        self.assertEqual({**found["answers"], "sku": "io.github.hana-ko.timer"}, {key: saved[key] for key in ("bundle", "package_name", "sku")})
        with database(self.folder) as db:
            draft = json.loads(db.execute("SELECT data FROM settings WHERE id=?", (guide.DRAFT_ID,)).fetchone()["data"])
        self.assertIn("sku", guide.defaulted(draft))
        self.assertIn("com.example.timer", (self.repo / "android/app/build.gradle").read_text())

    def test_the_sku_follows_an_unsaved_bundle_id_and_a_kept_android_id_is_said(self):
        found = self.start({"bundle": "com.example.typed"}, name_ids="nickname", name_base="hanako")["id_names"]
        self.assertEqual(["bundle", "sku"], [row["key"] for row in found["changes"]])
        found = self.start({"package_name": "com.example.own"}, name_ids="nickname", name_base="hanako")["id_names"]
        self.assertNotIn("package_name", found["answers"])
        self.assertTrue(any("com.example.own" in note for note in found["notes"]))

    def test_a_name_android_refuses_is_explained_once(self):
        with self.assertRaisesRegex(ValueError, "数字で始まる名前"):
            self.start(name_ids="github", name_base="1hana")
        with self.assertRaisesRegex(ValueError, "アプリの短い名前を、英字で"):
            self.start(name_ids="nickname", name_base="hana", name_app="2048game")

    def test_an_id_to_change_in_the_source_is_a_task(self):
        values = {"repo": str(self.repo), "platforms": "ios,android", "bundle": "com.example.new", "package_name": "same"}
        first = guide.outlook(values, [])["person"][0]
        self.assertEqual("アプリのソースのIDを、登録するIDにそろえる", first["title"])
        self.assertIn("com.example.timer", first["text"])
        self.assertFalse(guide.source_differences({**values, "bundle": "com.example.timer"}))

    def test_android_alone_can_follow_a_rule(self):
        found = self.start(name_ids="nickname", name_base="hanako", name_field="package_name")["id_names"]
        self.assertEqual({"package_name": "apps.hanako.timer"}, found["answers"])

    def test_the_sku_follows_a_changed_bundle_id_unless_it_was_chosen(self):
        answers = self.start({"bundle": "com.example.other"}, adopt_proposal=True)["start"]["answers"]
        self.assertEqual("com.example.other", answers["sku"])
        self.assertEqual("com.example.third", self.start({"bundle": "com.example.third"})["start"]["answers"]["sku"])
        self.start({"sku": "timer"})
        self.assertEqual("timer", self.start({"bundle": "com.example.fourth"})["start"]["answers"]["sku"])

    def test_a_registered_sku_is_never_replaced_by_the_proposed_one(self):
        saved = {"targets": {"ios": {"bundle": "com.example.timer", "sku": "old-sku"}}}
        proposed = {"targets": {"ios": {"bundle": "com.example.timer", "sku": "com.example.timer"}}}
        self.start({}, adopt_proposal=True)
        with database(self.folder) as db:
            draft = json.loads(db.execute("SELECT data FROM settings WHERE id=?", (guide.DRAFT_ID,)).fetchone()["data"])
        merged, kept = carry_registered(saved, proposed, guide.defaulted(draft))
        self.assertEqual("old-sku", merged["targets"]["ios"]["sku"])
        self.assertIn("ios.sku", kept)
        # Typed by the person this time: theirs.
        self.assertEqual("com.example.timer", carry_registered(saved, proposed)[0]["targets"]["ios"]["sku"])

    def test_an_id_the_source_does_not_hold_yet_is_said_before_the_build(self):
        from launchtower import start_source_warnings
        profile = {"repo": str(self.repo), "targets": {"ios": {"bundle": "com.example.new"}, "android": {"bundle": "com.example.timer"}}}
        text, = start_source_warnings(profile, "1.2.0")["version_warnings"]
        self.assertIn("com.example.new", text)
        self.assertIn("ソースを書き換えません", text)


if __name__ == "__main__":
    unittest.main()
