import argparse
import hashlib
import json
import struct
import subprocess
import zlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import start as guide
from assets import inspect_images
from intake import CODE_LISTS, checklist, code_list, identity
from launchtower import apple_answers, database, execute, fetch, save_config, screen_candidates, snapshot

ROUNDS_BY_KEY = __import__("start").FIELDS


class StartTests(unittest.TestCase):
    def test_partial_evidence_visible_in_both_presentations(self):
        for key in guide.repo_hints.PARTIAL:
            field = guide.FIELDS[key]
            suggestion = field["choices"][0]["value"]
            shown = guide.prefilled(field, [{"key": key, "value": suggestion, "evidence": ["Manifest"]}])
            for kind in ("hint", "choice_hint"):
                self.assertIn(guide.repo_hints.PARTIAL_NOTE, shown[kind])
                self.assertIn("Manifest", shown[kind])
                self.assertNotIn("Manifest", field[kind])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.folder = root / "workspace"
        self.repo = root / "app"
        self.repo.mkdir()
        for name in ("launchtower.device_inventory",):
            patcher = patch(name, return_value=None)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.choose_folder()

    def choose_folder(self):
        """The first question is the app folder; the other tests start after it. The folder is empty, so nothing is recommended."""
        self.start({"repo": str(self.repo)})

    def folder_reset(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "workspace"
        self.choose_folder()

    def start(self, answers=None, **flags):
        args = argparse.Namespace(command="start", answers_json=None if answers is None else json.dumps(answers),
                                  **{"finish": False, "register": False, **flags})
        with database(self.folder) as db:
            return execute(self.folder, db, args)["start"]

    def answer_all(self, **extra):
        values = {"platforms": "android,ios", "app_source": "new", "name": "Simple Timer", "framework": "flutter",
                  "repo": str(self.repo), "bundle": "dev.storegatetest.simpletimer", "bundle_confirm": "yes",
                  "version": "1.0.0", "build": "1", "default_language": "ja", "locales": "ja", "sku": "simple-timer", "package_name": "same", "app_type": "app",
                  "price_type": "free", "purchases": "no", "distribution": "easy", "apple_account": "have", "play_account": "personal", "mac": "no",
                  "pages_place": "github_pages", "pages_connect": "later", "pages_status": "planned", "tester_plan": "self", "tester_emails": "later", "contact_public": "pending", "listing_copy": "later",
                  "data": "local", "ads": "no", "age": "general", "sensitive_content": "none", "ugc": "no", "ai": "no",
                  "account_creation": "no", "app_access": "na", "rights": "owned", "encryption": "exempt", "regulated": "none",
                  "apple_category": "PRODUCTIVITY", "copyright_holder": "Example Inc."}
        return self.start({**values, **extra})

    def basics_draft(self, platforms):
        self.start({"platforms": platforms, "app_source": "new", "name": "Simple Timer"})
        return self.start({"bundle": "dev.storegatetest.simpletimer"})

    # F03-01: 全角スペースは通す。改行・タブは理由を言って断る。
    def test_a_wide_space_is_taken_in_the_folder_the_name_and_the_holder(self):
        wide = self.repo.parent / "開発\u3000アプリ"
        wide.mkdir()
        self.assertEqual(str(wide.resolve()), guide.clean("repo", str(wide)))
        for space in ("\u3000", "\u00a0"):
            self.assertEqual(f"かんたん{space}タイマー", guide.clean("name", f"かんたん{space}タイマー", {"platforms": "ios"}))
            self.assertEqual(f"山田{space}太郎", guide.clean("copyright_holder", f"山田{space}太郎"))
        self.folder_reset()
        saved = self.start({"repo": str(wide)})
        self.assertEqual(str(wide.resolve()), saved["answers"]["repo"])
        self.answer_all(repo=str(wide), name="かんたん\u3000タイマー", copyright_holder="山田\u3000太郎", bundle="dev.storegatetest.kantan")
        self.start(finish=True)
        self.assertEqual("registered", self.start(register=True)["state"])
        with database(self.folder) as db:
            profile = fetch(db, "profiles", "kantan")
        self.assertEqual(("かんたん\u3000タイマー", "山田\u3000太郎"), (profile["name"], profile["targets"]["ios"]["copyright_holder"]))

    def test_a_line_break_or_a_tab_is_refused_with_the_reason(self):
        for key, value in (("name", "Simple\tTimer"), ("copyright_holder", "Example\nInc."), ("name", "Simple\u200bTimer")):
            with self.assertRaisesRegex(ValueError, "改行・タブなどの見えない文字は使えません") as caught:
                guide.clean(key, value)
            self.assertIn(guide.FIELDS[key]["title"], str(caught.exception))
        with self.assertRaisesRegex(ValueError, "300文字以内"):
            guide.clean("name", "a" * 301)

    # F03-02: ビルド番号は、選んだストアが受け付ける形をすべて通し、断るときは範囲を言う。
    def test_a_ten_digit_build_number_is_taken_and_the_limit_is_said(self):
        android, apple, both = ({"platforms": value} for value in ("android", "ios", "android,ios"))
        for value in ("1", "2026122401", "2100000000"):
            for values in (android, apple, both, {}):
                self.assertEqual(value, guide.clean("build", value, values))
        for value in ("2100000001", "1.2", "12345678901"):
            for values in (android, both):
                with self.assertRaisesRegex(ValueError, "2100000000 以下の整数"):
                    guide.clean("build", value, values)
        with self.assertRaisesRegex(ValueError, "ピリオドは使えません"):
            guide.clean("build", "1.2", both)
        for value in ("1.2", "1.2.3"):
            self.assertEqual(value, guide.clean("build", value, apple))
        for value in ("1.2.3.4", "1.", "v1", "１"):
            with self.assertRaisesRegex(ValueError, "数字とピリオド"):
                guide.clean("build", value, apple)

    def test_a_build_number_answered_before_the_store_is_checked_again(self):
        self.folder_reset()
        self.answer_all(platforms="ios", build="1.2", bundle="dev.storegatetest.simpletimer")
        self.assertEqual("ready", self.start()["state"])
        report = self.start({"platforms": "android,ios"})
        self.assertIn("ビルド番号（選んだストアでは使えません。答え直してください）", report["blockers"])
        self.assertIn("build", report["repair_required"])

    # F03-06
    def test_another_default_language_needs_a_listing_language_before_the_files(self):
        self.folder_reset()
        report = self.answer_all(default_language="other", locales="pending")
        self.assertEqual("incomplete", report["state"])
        self.assertIn("locales", report["repair_required"])
        self.assertTrue(any("最初に選んだ言語が既定" in text for text in report["blockers"]))
        with self.assertRaises(ValueError):
            self.start(finish=True)
        ready = self.start({"locales": "fr-FR,ja"})
        self.assertEqual("ready", ready["state"])
        _, profile, _ = guide.files(ready["answers"])
        self.assertEqual("fr-FR", profile["targets"]["android"]["locales"][0])
        self.assertIn("最初に印を付けた言語が既定", guide.FIELDS["locales"]["choice_hint"])

    # F03-08
    def test_a_language_without_a_region_is_taken_when_the_stores_list_one_and_named_when_several(self):
        values = {"platforms": "android,ios"}
        self.assertEqual("ja,de-DE,nl-NL", guide.clean("locales", "ja,de,nl", values))
        for code, near in (("fr", "fr-CA・fr-FR"), ("es", "es-419・es-ES・es-MX・es-US"), ("pt", "pt-BR・pt-PT")):
            with self.assertRaisesRegex(ValueError, near):
                guide.clean("locales", code, values)
        with self.assertRaisesRegex(ValueError, "どちらの掲載言語の一覧にもありません"):
            guide.clean("locales", "xx", values)

    # F03-11・F02-08: 「使うアプリ」は聞かない。古い回答に残っていても受け取り、保存しない。
    def test_the_unused_question_is_not_asked_and_an_old_answer_to_it_is_taken_and_dropped(self):
        self.assertNotIn("app_source", [item["key"] for _, _, items in guide.ROUNDS for item in items])
        self.assertIn("app_source", guide.FIELDS)
        saved = self.start({"platforms": "ios", "app_source": "existing", "name": "Simple Timer"})
        self.assertNotIn("app_source", saved["answers"])
        self.assertEqual("ids", saved["round"]["key"])
        old = {"id": guide.DRAFT_ID, "answers": {"repo": str(self.repo), "platforms": "ios", "app_source": "pending", "name": "Simple Timer"}}
        report = guide.report(old, screen=True)
        self.assertNotIn("使うアプリ", report["undecided"])
        self.assertNotIn("app_source", [item["key"] for item in report["repair"]])
        self.assertNotIn("app_source", guide.update(old, {"bundle": "dev.storegatetest.simpletimer"})["answers"])

    def test_the_store_basics_are_asked_right_after_the_id(self):
        report = self.basics_draft("android")
        self.assertEqual("basics", report["round"]["key"])
        self.assertEqual(["default_language", "locales", "app_type", "price_type", "purchases"], [q["key"] for q in report["round"]["questions"]])
        self.assertNotIn("confirmation", report)
        free = [q for q in report["round"]["questions"] if q["key"] == "price_type"][0]
        self.assertIn("有料に変更できません", free["hint"])
        self.assertEqual(["free", "paid", "pending"], [o["value"] for o in free["options"]])

    def test_the_id_questions_carry_the_rules_in_japanese_and_say_which_cannot_change(self):
        report = self.start({"platforms": "android,ios", "app_source": "new", "name": "Simple Timer"})
        self.assertEqual("ids", report["round"]["key"])
        questions = {q["key"]: q for q in report["round"]["questions"]}
        bundle = questions["bundle"]
        self.assertTrue(bundle["irreversible"])
        self.assertIn("下のルール", bundle["hint"])
        for rule in bundle["rules"]:
            self.assertTrue(rule["source_url"].startswith("https://"))
            self.assertFalse(rule["message"].isascii())
            self.assertFalse(rule["title"].isascii())
        self.assertTrue(any(rule["irreversible"] for rule in bundle["rules"]))
        # 変えられる値（アプリかゲームか）には、変えられない印を付けない。
        self.assertFalse(questions.get("app_type", {}).get("irreversible", False))

    def test_quick_asks_only_what_registering_needs_and_the_rest_comes_later(self):
        report = self.start(quick=True)
        self.assertTrue(report["quick"])
        report = self.basics_draft("android,ios")
        self.assertEqual(8, report["round"]["of"])
        values = {"platforms": "android,ios", "app_source": "new", "name": "Simple Timer", "framework": "flutter",
                  "bundle": "dev.storegatetest.simpletimer", "bundle_confirm": "yes", "version": "1.0.0", "build": "1",
                  "default_language": "ja", "locales": "ja", "sku": "simple-timer", "package_name": "same", "app_type": "app",
                  "price_type": "free", "purchases": "no", "apple_account": "have", "play_account": "personal", "mac": "no"}
        ready = self.start(values)
        self.assertEqual("ready", ready["state"])
        self.assertIn("申告：データ・広告・対象年齢", ready["deferred"])
        self.start(finish=True)
        registered = self.start(register=True)
        self.assertEqual("registered", registered["state"])
        self.assertIn("--missing", registered["next"])
        with database(self.folder) as db:
            later = execute(self.folder, db, argparse.Namespace(
                command="start", app="simple-timer", missing=True, answers_json=None, finish=False, register=False))
        keys = {item["key"] for item in later["start_missing"]["missing"]}
        self.assertTrue({"pages_place", "data", "ads", "age", "regulated", "apple_category"} <= keys)
        with database(self.folder) as db:
            saved = execute(self.folder, db, argparse.Namespace(
                command="start", app="simple-timer", missing=True, answers_json=json.dumps({"pages_place": "github_pages", "ads": "no"}),
                finish=False, register=False))
            targets = fetch(db, "profiles", "simple-timer")["targets"]
        self.assertIn("ios.public_pages", saved["start_missing"]["added"])
        self.assertEqual("github_pages", targets["android"]["public_pages"])
        self.assertEqual("no", targets["ios"]["declarations"]["ads"])
        # 残りの回を今聞く進め方に戻せる。
        self.assertFalse(self.start(full=True)["quick"])

    def test_lists_are_offered_as_boxes_and_every_box_is_an_answer_the_engine_takes(self):
        report = self.basics_draft("android")
        locales = [q for q in report["round"]["questions"] if q["key"] == "locales"][0]
        self.assertTrue(locales["multi"])
        self.assertIn("印を付けます", locales["choice_hint"])
        codes = [choice["value"] for choice in locales["choices"]]
        self.assertIn("ja", codes)
        self.assertEqual(len(codes), len(set(codes)))
        for key in ("data_types", "regulated"):
            field = ROUNDS_BY_KEY[key]
            self.assertTrue(field["multi"])
            self.assertEqual(set(CODE_LISTS[key]), {choice["value"] for choice in field["choices"]})
            self.assertTrue(all(choice["label"] and not choice["label"].isascii() for choice in field["choices"]))
            every = ",".join(choice["value"] for choice in field["choices"] if choice["value"] != "none")
            self.assertEqual(sorted(every.split(",")), sorted(code_list(key, every).split(",")))
        self.assertEqual(["none"], ROUNDS_BY_KEY["regulated"]["exclusive"])
        self.assertEqual("regions", ROUNDS_BY_KEY["distribution_countries"]["choices_from"])
        builder = ROUNDS_BY_KEY["products"]["builder"]
        self.assertEqual(["subscription"], builder["repeating"])
        self.assertIn("P1M", [period["value"] for period in builder["periods"]])
        self.assertTrue(all("（Google Playだけ）" in period["label"] for period in builder["periods"] if period["value"] in ("P4W", "P4M", "P8M")))

    def test_the_owner_only_steps_come_first_and_grow_when_the_app_sells(self):
        report = self.basics_draft("android,ios")
        texts = [step["text"] for step in report["owner_steps"]]
        self.assertTrue(any("有料にするか" in text for text in texts))
        self.assertFalse(any("有料・課金:" in text for text in texts))
        free = self.answer_all()
        self.assertEqual(free["owner_steps"][0]["text"], free["procedures"][0]["text"])
        self.assertEqual(2, sum("トレーダー区分" in step["text"] for step in free["owner_steps"]))
        self.assertFalse(any("有料" in step["text"] for step in free["owner_steps"]))
        paid = self.start({"purchases": "yes"})
        sales = [step for step in paid["owner_steps"] if step["text"].startswith("有料・課金:")]
        self.assertEqual(4, len(sales))
        self.assertTrue(all(step["official_page"].startswith("https://") and step["verified_on"] for step in sales))
        self.assertTrue(all(step["who"] == "person" for step in paid["procedures"][:len(paid["owner_steps"])]))

    def test_the_price_and_purchase_answers_are_kept_for_both_stores(self):
        self.answer_all(price_type="paid", purchases="yes")
        self.start(finish=True)
        self.assertEqual("registered", self.start(register=True)["state"])
        with database(self.folder) as db:
            targets = fetch(db, "profiles", "simple-timer")["targets"]
        self.assertEqual(("paid", "paid"), (targets["ios"]["price_type"], targets["android"]["price_type"]))
        self.assertNotIn("app_type", targets["ios"])

    def test_a_japanese_name_is_accepted_and_the_internal_id_comes_from_the_bundle(self):
        self.start({"platforms": "android,ios", "app_source": "new", "name": "かんたんタイマー"})
        with self.assertRaises(ValueError):
            self.start({"name": "あ"})
        with self.assertRaises(ValueError):
            self.start({"name": "あ" * 31})
        report = self.answer_all(name="かんたんタイマー")
        rows = {row["key"]: row for row in report["confirmation"]}
        self.assertEqual(("かんたんタイマー", "simpletimer"), (rows["name"]["value"], rows["app_id"]["value"]))
        self.assertIn("変更できます", rows["name"]["note"])
        folder = Path(self.start(finish=True)["folder"])
        self.assertEqual("simpletimer", folder.name)
        profile = json.loads((folder / "profile.json").read_text())
        self.assertEqual(("simpletimer", "かんたんタイマー"), (profile["id"], profile["name"]))
        self.assertEqual("registered", self.start(register=True)["state"])

    def test_a_name_whose_only_latin_characters_are_digits_takes_the_id_from_the_bundle(self):
        report = self.answer_all(name="よるの1まい")
        rows = {row["key"]: row for row in report["confirmation"]}
        self.assertEqual("simpletimer", rows["app_id"]["value"])
        self.assertEqual(("timer-2", "simpletimer", ""), (guide.id_from("Timer 2", "com.example.simpletimer"),
                                                          guide.id_from("よるの1まい", "com.example.simpletimer"),
                                                          guide.id_from("2048", "")))

    def test_the_listing_languages_default_to_the_default_language_once_it_is_decided(self):
        def asked(report):
            return next((item for item in report["round"]["questions"] if item["key"] == "locales"), None)

        first = self.start({"repo": str(self.repo), "platforms": "android", "app_source": "new", "name": "Simple Timer",
                            "framework": "gradle", "bundle": "dev.storegatetest.simpletimer", "bundle_confirm": "yes",
                            "version": "1.0.0", "build": "1"})
        # 既定の言語が決まるまでは、掲載する言語に既定の答えはない。
        self.assertNotIn("default", asked(first))
        report = self.start({"default_language": "en-US"})
        self.assertEqual("en-US", asked(report)["default"])
        # 印を付けずに既定のまま進めると、既定の言語だけが掲載する言語になる。
        self.assertEqual("en-US", self.start(accept_defaults=True)["answers"]["locales"])

    def test_listing_languages_take_either_stores_code_and_each_store_gets_its_own(self):
        self.start({"platforms": "android,ios", "app_source": "new", "name": "Simple Timer"})
        with self.assertRaises(ValueError) as refused:
            self.start({"locales": "es-MX"})
        self.assertIn("Google Playの掲載言語の一覧にありません", str(refused.exception))
        with self.assertRaises(ValueError) as refused:
            self.start({"locales": "es-419"})
        self.assertIn("App Storeの掲載言語の一覧にありません", str(refused.exception))
        with self.assertRaises(ValueError) as refused:
            self.start({"locales": "ja,xx-YY"})
        self.assertIn("どちらの掲載言語の一覧にもありません", str(refused.exception))
        report = self.answer_all(locales="zh-CN, iw-IL, ja-jp, en", default_language="ja")
        rows = {row["key"]: row for row in report["confirmation"]}
        self.assertEqual("App Store ja、zh-Hans、he、en-US / Google Play ja-JP、zh-CN、iw-IL、en-US", rows["locales"]["value"])

    def test_a_language_only_one_store_lists_is_kept_when_only_that_store_is_chosen(self):
        self.start({"platforms": "ios", "app_source": "new", "name": "Simple Timer"})
        self.start({"locales": "ja, es-MX"})
        self.assertEqual(["ja", "es-MX"], guide.locales_of({"locales": "ja,es-MX", "default_language": "ja"}, "ios"))

    def test_each_store_can_have_its_own_id_and_the_sku_is_asked_for_apple(self):
        self.start({"platforms": "android,ios", "app_source": "new", "name": "Simple Timer"})
        with self.assertRaises(ValueError) as refused:
            self.start({"bundle": "dev.storegatetest.simple-timer"})
        # 画面に出る文なので、項目は題名で言う（内部のキー名は出さない）。
        self.assertIn("「Androidのパッケージ名」", str(refused.exception))
        self.assertNotIn("package_name", str(refused.exception))
        report = self.start({"bundle": "dev.storegatetest.simple-timer", "package_name": "dev.storegatetest.simple_timer"})
        self.assertEqual("basics", report["round"]["key"])
        with self.assertRaises(ValueError):
            self.start({"package_name": "dev.storegatetest.simple-timer"})
        for bad in ("-timer", "timer app", "タイマー"):
            with self.assertRaises(ValueError):
                self.start({"sku": bad})
        report = self.answer_all(bundle="dev.storegatetest.simple-timer", package_name="dev.storegatetest.simple_timer",
                                 sku="SIMPLE_TIMER.2026", locales="en-US, ja , fr-FR", default_language="ja")
        self.assertEqual("ready", report["state"])
        rows = {row["key"]: row for row in report["confirmation"]}
        self.assertEqual(("dev.storegatetest.simple-timer", "dev.storegatetest.simple_timer", "SIMPLE_TIMER.2026"),
                         (rows["bundle"]["value"], rows["package_name"]["value"], rows["sku"]["value"]))
        self.assertEqual(("fixed", "fixed", "unverified"), tuple(rows[key]["change"] for key in ("bundle", "sku", "default_language")))
        self.assertIn("アップロードした後", rows["bundle"]["note"])
        self.assertEqual("App Store ja、en-US、fr-FR / Google Play ja-JP、en-US、fr-FR", rows["locales"]["value"])
        folder = Path(self.start(finish=True)["folder"])
        targets = json.loads((folder / "profile.json").read_text())["targets"]
        self.assertEqual(("dev.storegatetest.simple-timer", "SIMPLE_TIMER.2026", ["ja", "en-US", "fr-FR"]),
                         (targets["ios"]["bundle"], targets["ios"]["sku"], targets["ios"]["locales"]))
        self.assertEqual(("dev.storegatetest.simple_timer", "dev.storegatetest.simple_timer", ["ja-JP", "en-US", "fr-FR"]),
                         (targets["android"]["bundle"], targets["android"]["store_id"], targets["android"]["locales"]))
        self.assertNotIn("sku", targets["android"])
        for path in ("listing/ios/en-US/name.txt", "listing/ios/fr-FR/description.txt", "listing/android/ja-JP/name.txt",
                     "listing/android/en-US/full_description.txt"):
            self.assertTrue((folder / path).is_file(), path)
        self.assertEqual("registered", self.start(register=True)["state"])

    def test_apple_alone_can_change_the_primary_language_and_play_stays_unverified(self):
        self.basics_draft("ios")
        report = self.start({"default_language": "en-US", "locales": "pending", "sku": "pending", "price_type": "free", "purchases": "no", "distribution": "easy"})
        rows = {row["key"]: row for row in report["confirmation"]}
        self.assertEqual(("changeable", "App Store en-US", "未定"),
                         (rows["default_language"]["change"], rows["locales"]["value"], rows["sku"]["value"]))
        self.assertTrue(rows["sku"]["source_url"].startswith("https://developer.apple.com/"))
        question = next(q for q in ROUNDS_BY_KEY["default_language"]["hint"].split("。") if "Google Play" in q)
        self.assertIn("未確認", question)

    def test_the_apple_category_and_copyright_holder_are_asked_last_and_saved_for_apple_only(self):
        report = self.answer_all(apple_category="pending", copyright_holder="pending")
        self.assertEqual("ready", report["state"])
        for bad in ("produc-tivity", "A1,B2,C3", "UTILITIES,UTILITIES", "9GAMES"):
            with self.assertRaises(ValueError):
                self.start({"apple_category": bad})
        with self.assertRaises(ValueError):
            self.start({"copyright_holder": "owner@example.com"})
        self.answer_all(apple_category="productivity, utilities", copyright_holder="Example Inc.")
        folder = Path(self.start(finish=True)["folder"])
        targets = json.loads((folder / "profile.json").read_text())["targets"]
        self.assertEqual((["PRODUCTIVITY", "UTILITIES"], "Example Inc."),
                         (targets["ios"]["categories"], targets["ios"]["copyright_holder"]))
        self.assertFalse({"categories", "copyright_holder"} & set(targets["android"]))
        self.assertEqual("registered", self.start(register=True)["state"])
        self.basics_draft_reset("android")
        self.assertFalse(any(FIELD["key"] in ("apple_category", "copyright_holder") and __import__("start").applies(
            FIELD, {"platforms": "android"}) for FIELD in ROUNDS_BY_KEY.values()))

    def test_questions_for_one_store_are_not_asked_for_the_other(self):
        report = self.basics_draft("ios")
        self.assertEqual(["default_language", "locales", "sku", "price_type", "purchases"], [q["key"] for q in report["round"]["questions"]])
        self.start({"default_language": "ja", "locales": "ja", "sku": "simple-timer", "package_name": "same", "price_type": "free", "purchases": "no", "distribution": "easy", "bundle_confirm": "yes", "framework": "xcode", "repo": str(self.repo),
                    "pages_place": "later", "tester_plan": "self", "tester_emails": "later", "contact_public": "pending", "listing_copy": "later", "version": "1.0.0", "build": "1"})
        report = self.start()
        self.assertEqual(["apple_account", "mac"], [q["key"] for q in report["round"]["questions"]])
        self.basics_draft_reset("android")
        self.start({"default_language": "ja", "locales": "ja", "sku": "simple-timer", "package_name": "same", "app_type": "app", "price_type": "free", "purchases": "no", "distribution": "easy", "bundle_confirm": "yes",
                    "framework": "gradle", "repo": str(self.repo), "pages_place": "later", "tester_plan": "self", "tester_emails": "later", "contact_public": "pending", "listing_copy": "later", "version": "1.0.0", "build": "1"})
        self.assertEqual(["play_account"], [q["key"] for q in self.start()["round"]["questions"]])

    def basics_draft_reset(self, platforms):
        self.start({"platforms": platforms})
        return self.start()

    def test_the_confirmation_table_lists_the_values_that_cannot_change_with_their_sources(self):
        self.basics_draft("android")
        report = self.start({"default_language": "ja", "locales": "ja", "sku": "simple-timer", "package_name": "same", "app_type": "app", "price_type": "free", "purchases": "no", "distribution": "easy"})
        self.assertEqual("identity", report["round"]["key"])
        rows = {row["key"]: row for row in report["confirmation"]}
        self.assertEqual(["name", "app_id", "bundle", "default_language", "locales", "app_type", "price_type"], list(rows))
        self.assertEqual(("simple-timer", ""), (rows["app_id"]["value"], rows.pop("app_id")["source_url"]))
        self.assertEqual("Google Play ja-JP", rows["locales"]["value"])
        self.assertEqual("Simple Timer", rows["name"]["value"])
        self.assertEqual("日本語", rows["default_language"]["value"])
        self.assertEqual("無料", rows["price_type"]["value"])
        self.assertEqual("fixed", rows["price_type"]["change"])
        self.assertEqual("fixed", rows["bundle"]["change"])
        self.assertEqual("unverified", rows["default_language"]["change"])
        for row in rows.values():
            self.assertTrue(row["source_url"].startswith("https://support.google.com/"))
        self.assertIn("| 無料 / 有料 | 無料 |", report["confirmation_table"])
        self.assertTrue(any(step["who"] == "browser" and "確認表" in step["text"] for step in report["procedures"]))
        self.assertTrue(any("store-ids" in step["text"] and "record-readback" in step["text"] for step in report["procedures"]))

    def test_pending_basics_show_as_undecided_and_block_the_files_for_android(self):
        self.answer_all(price_type="pending")
        report = self.start()
        self.assertEqual("incomplete", report["state"])
        self.assertIn("無料か有料か", report["blockers"])
        self.assertEqual("未定", {row["key"]: row["value"] for row in report["confirmation"]}["price_type"])

    def test_the_basics_are_saved_in_the_profile_and_ios_needs_only_the_language(self):
        self.answer_all(default_language="en-US", app_type="game", price_type="paid")
        self.start(finish=True)
        written = json.loads((self.folder / "starts" / "simple-timer" / "profile.json").read_text())
        self.assertEqual(("en-US", "game", "paid"), tuple(written["targets"]["android"][k] for k in ("default_language", "app_type", "price_type")))
        self.assertEqual({"bundle", "build_method", "build_command", "default_language", "price_type", "locales", "sku", "categories", "copyright_holder"}, set(written["targets"]["ios"]) - {"public_pages", "public_pages_status", "public_pages_connect", "tester_plan", "tester_emails", "contact_public", "listing_copy", "declarations", "distribution"})
        self.assertEqual("registered", self.start(register=True)["state"])

    def test_a_basics_answer_outside_the_choices_is_refused(self):
        with self.assertRaises(ValueError):
            self.start({"price_type": "freemium"})
        with self.assertRaises(ValueError):
            self.start({"default_language": "xx"})

    def test_a_profile_registered_before_the_basics_existed_still_loads(self):
        profile = {"id": "old-app", "name": "Old App", "repo": str(self.repo),
                   "targets": {"android": {"bundle": "dev.storegatetest.old", "build_method": "gradle", "store_id": "dev.storegatetest.old"}}}
        path = self.repo / "profile.json"
        path.write_text(json.dumps(profile))
        with database(self.folder) as db:
            execute(self.folder, db, argparse.Namespace(command="register", file=path))
            self.assertNotIn("price_type", fetch(db, "profiles", "old-app")["targets"]["android"])

    def test_a_registered_draft_gives_way_to_the_next_app(self):
        self.answer_all()
        self.start(finish=True)
        self.assertEqual("registered", self.start(register=True)["state"])
        report = self.start()
        self.assertEqual({}, report["answers"])
        self.assertEqual(1, report["round"]["number"])

    def test_an_internal_id_another_app_uses_is_never_overwritten_and_another_id_can_be_chosen(self):
        self.answer_all()
        self.start(finish=True)
        self.start(register=True)
        # Another app in another folder, with the same name, gets the same internal ID from the name.
        other = self.repo.parent / "other-app"
        other.mkdir()
        self.start({"repo": str(other)})
        self.answer_all(repo=str(other), bundle="dev.storegatetest.othertimer")
        with self.assertRaisesRegex(ValueError, r"simple-timer.*start --id"):
            self.start(finish=True)
        with database(self.folder) as db:
            self.assertEqual(str(self.repo.resolve()), fetch(db, "profiles", "simple-timer")["repo"])
        self.assertEqual(str(self.repo.resolve()), json.loads((self.folder / "starts/simple-timer/profile.json").read_text())["repo"])
        with self.assertRaisesRegex(ValueError, "管理名"):
            self.start(app_id="Other Timer")
        report = self.start(app_id="other-timer")
        self.assertEqual("other-timer", next(row["value"] for row in report["confirmation"] if row["key"] == "app_id"))
        self.assertEqual("files_ready", self.start(finish=True)["state"])
        self.assertEqual("registered", self.start(register=True)["state"])
        with database(self.folder) as db:
            self.assertEqual(str(other.resolve()), fetch(db, "profiles", "other-timer")["repo"])
            self.assertEqual(str(self.repo.resolve()), fetch(db, "profiles", "simple-timer")["repo"])

    def quick_answers(self, **extra):
        """What the short way asks before adding: nothing about testers, contacts, the listing writer or declarations."""
        values = {"platforms": "android,ios", "app_source": "new", "name": "Simple Timer", "framework": "flutter",
                  "bundle": "dev.storegatetest.simpletimer", "package_name": "same", "bundle_confirm": "yes", "version": "1.0.0",
                  "build": "1", "default_language": "ja", "locales": "ja", "sku": "simple-timer", "app_type": "app",
                  "price_type": "free", "purchases": "no", "apple_account": "have", "play_account": "personal", "mac": "no"}
        return self.start({**values, **extra}, quick=True)

    def add_again(self, **extra):
        self.start({"repo": str(self.repo)}, quick=True)
        report = self.quick_answers(**extra)
        self.assertEqual("ready", report["state"])
        finished = self.start(finish=True, confirm_files=report.get("file_token"))
        return self.start(register=True, confirm_files=finished.get("file_token"))

    def test_adding_a_registered_app_again_keeps_the_ids_and_answers_saved_since(self):
        self.start({"repo": str(self.repo)}, quick=True)
        self.assertEqual("ready", self.quick_answers()["state"])
        self.start(finish=True)
        first = self.start(register=True)
        self.assertNotIn("kept_registered", first)
        self.assertGreater(first["common_open"], 0)
        production = "simple-timer/ios/1.0.0/1/production"
        with database(self.folder) as db:
            execute(self.folder, db, argparse.Namespace(command="store-ids", app="simple-timer", values_json=json.dumps(
                {"ios": {"store_id": "6470000001", "team_id": "ABCDE12345"}, "android": {"play_console_developer_id": "123", "play_console_app_id": "456"}})))
            execute(self.folder, db, argparse.Namespace(
                command="start", app="simple-timer", missing=True, finish=False, register=False,
                answers_json=json.dumps({"data": "local", "ads": "no", "age": "general", "listing_copy": "self",
                                         "tester_plan": "others", "tester_count": "12", "tester_emails": "ready",
                                         "apple_category": "PRODUCTIVITY"})))
            execute(self.folder, db, argparse.Namespace(command="intake", id=production, revision=None,
                                                        answers_json=json.dumps({"account_setup": "ready"})))
            saved_at = fetch(db, "releases", production)["intake"]["saved_at"]
            before = fetch(db, "profiles", "simple-timer")
        # The folder is named as an app that is added already, before anything is answered again.
        again = self.start({"repo": str(self.repo)}, quick=True)
        self.assertEqual([{"id": "simple-timer", "name": "Simple Timer", "platforms": ["android", "ios"]}], again["registered_apps"])
        result = self.add_again()
        self.assertEqual("registered", result["state"])
        self.assertIn("ios.store_id", result["kept_registered"])
        self.assertIn("ios.declarations.data", result["kept_registered"])
        self.assertIn("追加済み", result["kept_note"])
        with database(self.folder) as db:
            after = fetch(db, "profiles", "simple-timer")
            ios, android = after["targets"]["ios"], after["targets"]["android"]
            self.assertEqual(("6470000001", "ABCDE12345", ["PRODUCTIVITY"]), (ios["store_id"], ios["team_id"], ios["categories"]))
            self.assertEqual("123", android["play_console_developer_id"])
            for target in (ios, android):
                self.assertEqual({"data": "local", "ads": "no", "age": "general"}, target["declarations"])
                self.assertEqual(("self", "others", "12", "ready"), (target["listing_copy"], target["tester_plan"],
                                                                     target["tester_count"], target["tester_emails"]))
            self.assertEqual(before["targets"], after["targets"])
            self.assertEqual(saved_at, fetch(db, "releases", production)["intake"]["saved_at"])
            setup = next(item for item in checklist(fetch(db, "releases", production), ios)["fields"] if item["key"] == "account_setup")
            self.assertEqual(("ready", "saved"), (setup["value"], setup["state"]))
            self.assertEqual(result["common_open"], len(guide.open_keys(after, fetch(db, "releases", production))))

    # R6-01: 追加済みのアプリを、対象ストアを減らして追加し直すと、外したストアの設定が消えて途中で止まっていた。
    def test_adding_a_registered_app_again_with_fewer_stores_is_refused_before_anything_is_replaced(self):
        self.start({"repo": str(self.repo)}, quick=True)
        self.assertEqual("ready", self.quick_answers()["state"])
        self.start(finish=True)
        self.start(register=True)
        with database(self.folder) as db:
            execute(self.folder, db, argparse.Namespace(command="store-ids", app="simple-timer", values_json=json.dumps(
                {"android": {"play_console_developer_id": "123", "play_console_app_id": "456"}})))
            before = fetch(db, "profiles", "simple-timer")
        self.start({"repo": str(self.repo)}, quick=True)
        report = self.quick_answers(platforms="ios")
        # 確認の段で、外れるストアを名前で言う。
        self.assertEqual(["android"], report["dropped_stores"])
        self.assertIn("Google Play", report["dropped_note"])
        finished = self.start(finish=True, confirm_files=report.get("file_token"))
        for _ in range(2):  # やり直しても同じ文で止まり、何も置き換えない
            with self.assertRaises(ValueError) as refused:
                self.start(register=True, confirm_files=finished.get("file_token"))
            self.assertIn("Google Play", str(refused.exception))
            self.assertIn("保存済みの内容は変えていません", str(refused.exception))
        with database(self.folder) as db:
            self.assertEqual(before, fetch(db, "profiles", "simple-timer"))
            self.assertEqual("android", fetch(db, "releases", "simple-timer/android/1.0.0/1/production")["platform"])
        # 対象ストアを戻せば、今までどおり追加し直せる。外れるストアが無いときは、知らせも出ない。
        self.start({"repo": str(self.repo)}, quick=True)
        report = self.quick_answers()
        self.assertNotIn("dropped_stores", report)
        finished = self.start(finish=True, confirm_files=report.get("file_token"))
        self.assertEqual("registered", self.start(register=True, confirm_files=finished.get("file_token"))["state"])
        with database(self.folder) as db:
            self.assertEqual("123", fetch(db, "profiles", "simple-timer")["targets"]["android"]["play_console_developer_id"])

    # R6-02: Launch Towerの既定を採用しただけの答えは、追加済みのアプリで決めてあった配信国とポリシーの置き場所に勝たない。
    def test_an_adopted_default_does_not_replace_what_the_registered_app_decided(self):
        self.start({"repo": str(self.repo)}, quick=True)
        self.quick_answers()
        self.start(finish=True)
        self.start(register=True)
        production = "simple-timer/ios/1.0.0/1/production"
        decided = {"distribution": "specific", "distribution_countries": "JP,US", "pages_place": "own_site", "pages_status": "live"}
        with database(self.folder) as db:
            execute(self.folder, db, argparse.Namespace(command="start", app="simple-timer", missing=True, finish=False,
                                                        register=False, answers_json=json.dumps(decided)))
            before = fetch(db, "profiles", "simple-timer")["targets"]["ios"]
            self.assertEqual(["JP", "US"], fetch(db, "releases", production)["regions"])

        def adopt_and_add(**typed):
            self.start({"repo": str(self.repo)}, quick=True)
            with database(self.folder) as db:
                draft = db.execute("SELECT data FROM settings WHERE id=?", (guide.DRAFT_ID,)).fetchone()
                draft = json.loads(draft["data"])
                rows = guide.proposal(draft, screen_candidates(db, draft))
            # What this Mac has (Xcode, a certificate) may add account rows; they are not what is checked here.
            self.assertEqual({"distribution": ("easy", ["Launch Towerの既定"]), "pages_place": ("github_pages", ["Launch Towerの既定"])},
                             {row["key"]: (row["value"], row["evidence"]) for row in rows if row["key"] not in guide.ACCOUNT_FIELDS})
            adopted = self.start({}, adopt_proposal=True, proposal_token=guide.proposal_fingerprint(draft, rows), quick=True)
            self.assertEqual("easy", adopted["answers"]["distribution"])
            report = self.quick_answers(**typed)
            self.assertEqual("ready", report["state"])
            finished = self.start(finish=True, confirm_files=report.get("file_token"))
            return self.start(register=True, confirm_files=finished.get("file_token"))
        result = adopt_and_add()
        for name in ("ios.distribution", "ios.distribution_countries", "ios.public_pages", "ios.public_pages_status"):
            self.assertIn(name, result["kept_registered"])
        self.assertIn("ios.production.regions", result["kept_registered"])
        with database(self.folder) as db:
            after = fetch(db, "profiles", "simple-timer")["targets"]["ios"]
            for key in ("distribution", "distribution_countries", "public_pages", "public_pages_status"):
                self.assertEqual(before[key], after[key], key)
            release = fetch(db, "releases", production)
            self.assertEqual((["JP", "US"], None), (release["regions"], release.get("region_scope")))
        # 採用のあとで本人が同じ質問に答えたら、それは今回の答えとして勝つ（既定と同じ値でも）。
        result = adopt_and_add(distribution="easy")
        self.assertNotIn("ios.distribution", result.get("kept_registered", []))
        with database(self.folder) as db:
            after = fetch(db, "profiles", "simple-timer")["targets"]["ios"]
            self.assertEqual(("easy", "own_site"), (after["distribution"], after["public_pages"]))
            self.assertEqual("worldwide", fetch(db, "releases", production).get("region_scope"))

    # R6-05: 追加し直しても、確認リストで決めたバージョンの公開方法は「手動」に戻らない。
    def test_adding_again_keeps_the_publication_decided_for_a_version(self):
        self.start({"repo": str(self.repo)}, quick=True)
        self.quick_answers()
        self.start(finish=True)
        self.start(register=True)
        production = "simple-timer/ios/1.0.0/1/production"
        with database(self.folder) as db:
            execute(self.folder, db, argparse.Namespace(command="intake", id=production, revision=None,
                                                        answers_json=json.dumps({"publication": "automatic"})))
            self.assertEqual("automatic", fetch(db, "releases", production)["publication"])
        result = self.add_again()
        self.assertIn("ios.production.publication", result["kept_registered"])
        self.assertNotIn("android.production.publication", result["kept_registered"])
        self.assertIn("追加済み", result["kept_note"])
        with database(self.folder) as db:
            release = fetch(db, "releases", production)
            ios = fetch(db, "profiles", "simple-timer")["targets"]["ios"]
            self.assertEqual("automatic", release["publication"])
            fields = {item["key"]: item for item in checklist(release, ios)["fields"]}
            self.assertEqual(("automatic", "saved"), (fields["publication"]["value"], fields["publication"]["state"]))
            self.assertEqual("manual", fetch(db, "releases", "simple-timer/android/1.0.0/1/production")["publication"])

    def test_a_version_whose_store_is_gone_from_the_profile_is_said_in_words(self):
        self.start({"repo": str(self.repo)}, quick=True)
        self.quick_answers()
        self.start(finish=True)
        self.start(register=True)
        with database(self.folder) as db:
            profile = fetch(db, "profiles", "simple-timer")
            del profile["targets"]["android"]
            import launchtower
            save_config(db, "profiles", profile)
            with self.assertRaises(ValueError) as refused:
                execute(self.folder, db, argparse.Namespace(command="status", id="simple-timer/android/1.0.0/1/production"))
            self.assertIn("Google Play", str(refused.exception))
            # 対象に無いストアのバージョンがあっても、ビルド設定の読み取りは止まらない。
            self.assertEqual(["ios"], list(launchtower.fill_build_settings(self.folder, db, "simple-timer")))

    def test_a_declaration_answered_once_for_the_app_starts_every_versions_checklist(self):
        """短縮で追加した直後は、申告をバージョンごとに聞くことになる。共通の質問に先に答えれば、どのバージョンにも入る。"""
        self.start({"repo": str(self.repo)}, quick=True)
        self.quick_answers()
        self.start(finish=True)
        registered = self.start(register=True)
        versions = [name for name in registered["releases"] if name.endswith("/production")]
        self.assertEqual(2, len(versions))

        def declared(name):
            with database(self.folder) as db:
                release = fetch(db, "releases", name)
                target = fetch(db, "profiles", "simple-timer")["targets"][release["platform"]]
                return {item["key"]: item for item in checklist(release, target)["fields"] if item["key"] in ("data", "ads", "age")}
        for name in versions:
            self.assertEqual({"missing"}, {item["state"] for item in declared(name).values()})
            self.assertEqual({None}, {item["common"] for item in declared(name).values()})
        with database(self.folder) as db:
            saved = execute(self.folder, db, argparse.Namespace(
                command="start", app="simple-timer", missing=True, finish=False, register=False,
                answers_json=json.dumps({"data": "local", "ads": "no", "age": "general"})))["start_missing"]
        self.assertEqual(registered["common_open"] - 3, len(saved["missing"]))
        for name in versions:
            self.assertEqual({"prefilled"}, {item["state"] for item in declared(name).values()})
            self.assertEqual({"data": "local", "ads": "no", "age": "general"},
                             {key: item["common"] for key, item in declared(name).items()})

    def test_an_answer_given_this_time_wins_over_the_saved_one_and_a_new_version_keeps_the_rest(self):
        self.start({"repo": str(self.repo)}, quick=True)
        self.quick_answers()
        self.start(finish=True)
        self.start(register=True)
        with database(self.folder) as db:
            execute(self.folder, db, argparse.Namespace(command="store-ids", app="simple-timer",
                                                        values_json=json.dumps({"ios": {"store_id": "6470000001"}})))
            execute(self.folder, db, argparse.Namespace(
                command="start", app="simple-timer", missing=True, finish=False, register=False,
                answers_json=json.dumps({"data": "transmitted", "data_types": "location", "tracking": "no",
                                         "tester_plan": "others", "tester_count": "12", "tester_emails": "ready"})))
        # 今回は申告とテスターにも答える。答えた組は今回の値になり、前の「送るデータの種類」「人数」は付かない。
        result = self.add_again(version="1.1.0", build="2", locales="ja,en-US", data="local", tester_plan="self", tester_emails="later")
        self.assertIn("simple-timer/ios/1.1.0/2/production", result["releases"])
        with database(self.folder) as db:
            ios = fetch(db, "profiles", "simple-timer")["targets"]["ios"]
        self.assertEqual("6470000001", ios["store_id"])
        self.assertEqual(["ja", "en-US"], ios["locales"])
        self.assertEqual({"data": "local"}, ios["declarations"])
        self.assertEqual(("self", "later"), (ios["tester_plan"], ios["tester_emails"]))
        self.assertNotIn("tester_count", ios)

    def test_what_is_kept_follows_the_answers_and_not_the_other_way_round(self):
        from registration import carry_registered
        saved = {"targets": {
            "ios": {"bundle": "com.example.a", "build_method": "xcode", "scheme": "App", "store_id": "1234567", "ids_filled": {},
                    "platform": "ios", "products": [{"id": "pro"}], "base_territory": "JPN", "distribution": "specific",
                    "distribution_countries": ["JP"], "public_pages": "own_site", "public_pages_status": "live",
                    "contact_public": "app", "contact_ready": "ready", "declarations": {"data": "transmitted", "data_types": "location"}},
            "android": {"bundle": "com.example.old", "build_method": "gradle", "play_console_app_id": "1"}}}
        answered = {"targets": {
            "ios": {"bundle": "com.example.a", "build_method": "flutter", "distribution": "easy", "public_pages": "later",
                    "public_pages_status": "undecided", "contact_public": "pending", "declarations": {"ads": "no"}},
            "android": {"bundle": "com.example.b", "build_method": "gradle"}}}
        before = json.dumps(answered, sort_keys=True)
        merged, kept = carry_registered(saved, answered)
        self.assertEqual(before, json.dumps(answered, sort_keys=True), "the answers themselves are not changed")
        ios = merged["targets"]["ios"]
        self.assertEqual("1234567", ios["store_id"])
        self.assertEqual(("own_site", "live"), (ios["public_pages"], ios["public_pages_status"]), "left for later this time: kept")
        self.assertEqual(("app", "ready"), (ios["contact_public"], ios["contact_ready"]))
        self.assertEqual("easy", ios["distribution"])
        self.assertEqual({"data": "transmitted", "data_types": "location", "ads": "no"}, ios["declarations"])
        for dropped in ("distribution_countries", "scheme", "products", "base_territory", "ids_filled", "platform"):
            self.assertNotIn(dropped, ios, dropped)
        self.assertEqual({"bundle": "com.example.b", "build_method": "gradle"}, merged["targets"]["android"], "another store ID is another app")
        self.assertEqual(sorted(["ios.store_id", "ios.public_pages", "ios.public_pages_status", "ios.contact_public", "ios.contact_ready",
                                 "ios.declarations.data", "ios.declarations.data_types"]), sorted(kept))

    def test_the_register_command_still_replaces_a_profile_as_written(self):
        """`register <file>` is how a profile is edited: a value taken out of the file is taken out of the ledger."""
        self.answer_all()
        folder = Path(self.start(finish=True)["folder"])
        self.start(register=True)
        with database(self.folder) as db:
            execute(self.folder, db, argparse.Namespace(command="store-ids", app="simple-timer",
                                                        values_json=json.dumps({"ios": {"team_id": "ABCDE12345"}})))
            self.assertEqual("ABCDE12345", fetch(db, "profiles", "simple-timer")["targets"]["ios"]["team_id"])
            again = execute(self.folder, db, argparse.Namespace(command="register", file=folder / "profile.json"))
            self.assertNotIn("team_id", fetch(db, "profiles", "simple-timer")["targets"]["ios"])
            # F10-01: 外れた項目は名前で返す。入れ直す手も言う。
            self.assertIn("ios.team_id", again["dropped"])
            self.assertIn("store-ids", again["dropped_note"])
            same = execute(self.folder, db, argparse.Namespace(command="register", file=folder / "profile.json"))
            self.assertNotIn("ios.team_id", same.get("dropped", []))

    def test_the_version_to_add_is_shown_and_a_source_that_names_another_is_said(self):
        self.answer_all()
        ready = self.start(screen=True)
        self.assertEqual(("ready", "1.0.0", "1"), (ready["state"], ready["version"], ready["build"]))
        self.assertNotIn("version_warnings", ready)
        (self.repo / "pubspec.yaml").write_text("name: simple_timer\nversion: 1.1.0+2\n")
        for report in (self.start(screen=True), self.start(finish=True, screen=True)):
            self.assertEqual(("1.0.0", "1"), (report["version"], report["build"]))
            self.assertEqual(1, len(report["version_warnings"]))
            self.assertIn("1.1.0", report["version_warnings"][0])
            self.assertIn("pubspec.yaml", report["version_warnings"][0])
            self.assertNotIn("版", report["version_warnings"][0])
        registered = self.start(register=True, screen=True)
        self.assertEqual(("registered", "1.0.0"), (registered["state"], registered["version"]))
        self.assertTrue(registered["version_warnings"])

    def test_a_category_can_be_named_or_given_as_an_id_and_is_saved_as_the_id(self):
        item = guide.FIELDS["apple_category"]
        self.assertEqual([], item["options"], "not a closed list: an ID outside the candidates is still accepted")
        self.assertTrue(item["free_entry"])
        self.assertEqual(set(guide.repo_hints.CATEGORIES.values()), {row["value"] for row in item["candidates"]})
        self.assertNotIn("API", item["hint"])
        self.assertEqual("PRODUCTIVITY,GAMES", guide.clean("apple_category", "仕事効率化、ゲーム"))
        self.assertEqual("BOOKS,PRODUCTIVITY", guide.clean("apple_category", "books, 仕事効率化"))
        self.assertEqual("仕事効率化（PRODUCTIVITY）、BOOKS", guide.label_of("apple_category", "PRODUCTIVITY,BOOKS"))
        for refused in ("本", "PRODUCTIVITY,GAMES,NEWS", "ゲーム,GAMES"):
            with self.assertRaisesRegex(ValueError, "IDで書"):
                guide.clean("apple_category", refused)
        self.assertEqual(["PRODUCTIVITY", "GAMES"], guide.files({**self.answer_all()["answers"], "apple_category": "PRODUCTIVITY,GAMES"})[1]
                         ["targets"]["ios"]["categories"])
        for field in guide.FIELDS.values():
            self.assertNotIn("`", field["hint"].split("\n")[0] if field["key"] == "pages_status" else "")

    def test_the_short_way_names_what_is_answered_after_adding_in_one_line(self):
        self.start({"repo": str(self.repo)}, quick=True)
        report = self.quick_answers()
        self.assertEqual("ready", report["state"])
        later = [note for note in report["notes"] if note.startswith("次の質問は、追加した後で答えます")]
        self.assertEqual(1, len(later))
        for word in ("テストに入れる人", "ストアの連絡先メール", "ストア掲載文の書き手", "申告"):
            self.assertIn(word, later[0])
        self.assertEqual(1, later[0].count("申告"))
        self.assertFalse([note for note in report["notes"] if "未定です" in note], report["notes"])
        # 答えた上で「未定」「あとで」にした項目の注記は残す。
        answered = self.start({"tester_plan": "pending", "listing_copy": "later", "data": "pending"}, quick=True)["notes"]
        self.assertTrue(any(note.startswith("テスターが未定です") for note in answered))
        declared = [note for note in answered if note.startswith("申告が未定です")]
        self.assertEqual(1, len(declared))
        self.assertIn(guide.FIELDS["data"]["title"], declared[0])
        self.assertNotIn(guide.FIELDS["ads"]["title"], declared[0])
        # すべての回を聞く進め方では、今までどおり未回答を1件ずつ言う。
        self.folder_reset()
        full = self.start({key: value for key, value in self.answer_all()["answers"].items()
                           if key not in ("tester_plan", "tester_emails")}, full=True)
        self.assertTrue(full["notes"])

    def test_files_another_folders_draft_wrote_are_not_overwritten_but_this_drafts_own_are(self):
        self.answer_all()
        self.start(finish=True)
        # Changing an answer of the same draft and finishing again rewrites its own files.
        self.answer_all(bundle="dev.storegatetest.simpletimer2")
        self.assertEqual("files_ready", self.start(finish=True)["state"])
        other = self.repo.parent / "other-app"
        other.mkdir()
        self.start({"repo": str(other)})
        self.answer_all(repo=str(other))
        # Two registrations are open, so a finish that does not name its folder stops before it writes anything.
        with self.assertRaisesRegex(ValueError, "複数あります"):
            self.start(finish=True)
        with self.assertRaisesRegex(ValueError, "未登録の別のアプリ"):
            self.start({"repo": str(other)}, finish=True)

    def test_registering_a_profile_file_over_another_app_is_refused(self):
        self.answer_all()
        self.start(finish=True)
        self.start(register=True)
        other = self.repo.parent / "other-app"
        other.mkdir()
        source = self.repo.parent / "profile.json"
        source.write_text(json.dumps({"id": "simple-timer", "name": "Other", "repo": str(other), "targets": {
            "android": {"bundle": "dev.storegatetest.other", "build_method": "ci", "store_id": "dev.storegatetest.other"}}}))
        with database(self.folder) as db:
            with self.assertRaisesRegex(ValueError, "別のアプリ"):
                execute(self.folder, db, argparse.Namespace(command="register", file=source))
            self.assertEqual(str(self.repo.resolve()), fetch(db, "profiles", "simple-timer")["repo"])

    def test_the_app_folder_is_asked_first_and_other_answers_do_not_skip_it(self):
        self.folder = self.folder.parent / "untouched"
        report = self.start()
        self.assertEqual(("in_progress", 1, ["repo"]),
                         (report["state"], report["round"]["number"], [q["key"] for q in report["round"]["questions"]]))
        for answers in ({"platforms": "ios", "name": "Simple Timer"}, {"repo": "pending"}):
            self.assertEqual("repo", self.start(answers)["round"]["key"])
        self.assertEqual("ids", self.start({"repo": str(self.repo), "app_source": "new"})["round"]["key"])

    def test_first_round_asks_for_platforms_first_with_at_most_three_questions(self):
        report = self.start()
        self.assertEqual("in_progress", report["state"])
        self.assertEqual(["platforms", "name"], [q["key"] for q in report["round"]["questions"]])
        self.assertEqual(2, report["round"]["number"])

    def test_coming_soon_stores_are_listed_with_the_choices_but_cannot_be_chosen(self):
        asked = self.start()["round"]["questions"][0]
        soon = {row["value"]: row for row in asked["coming_soon"]}
        self.assertLessEqual({"chrome_web_store", "edge_addons", "firefox_addons", "safari_extension", "microsoft_store", "steam",
                              "galaxy_store", "japan_alternative", "watchos", "wear_os"}, set(soon))
        self.assertEqual(len(soon), len(asked["coming_soon"]))
        self.assertFalse(set(soon) & set(guide.PLATFORMS))
        self.assertTrue(all(row["label"] and row["group"] for row in soon.values()))
        self.assertEqual("拡張機能", soon["safari_extension"]["group"])
        self.assertIn("準備中", asked["hint"])
        for answer, store in (("chrome_web_store", "Chrome ウェブストア"), ("ios,microsoft_store", "Microsoft Store"),
                              ("steam", "Steam"), ("android,safari_extension", "Safari 拡張（App Store）")):
            with self.subTest(answer=answer):
                with self.assertRaises(ValueError) as caught:
                    self.start({"platforms": answer})
                self.assertIn(f"{store}は準備中", str(caught.exception))
                self.assertIn("ios, android, macos", str(caught.exception))
        self.assertNotIn("platforms", self.start()["answers"])
        self.assertEqual("ios", self.start({"platforms": "ios"})["answers"]["platforms"])

    def test_rounds_advance_and_stay_resumable_across_calls(self):
        self.start({"platforms": "ios, android", "app_source": "new", "name": "Simple Timer"})
        report = self.start()
        self.assertEqual("ids", report["round"]["key"])
        self.assertEqual("android,ios", report["answers"]["platforms"])
        self.assertTrue(all(len(self.start()["round"]["questions"]) <= 3 for _ in range(1)))

    def test_pending_is_accepted_and_listed_but_blocks_registration_files(self):
        self.answer_all(version="pending")
        report = self.start()
        self.assertIn("最初の版", report["undecided"])
        self.assertEqual("incomplete", report["state"])
        with self.assertRaises(ValueError):
            self.start(finish=True)

    def test_urls_contacts_and_bad_ids_are_refused_and_nothing_is_saved(self):
        for answers in ({"name": "me@example.org"}, {"name": "https://example.org"}, {"bundle": "nodots"},
                        {"platforms": "windows"}, {"repo": "relative/path"}, {"unknown": "x"}):
            with self.assertRaises(ValueError):
                self.start(answers)
        self.assertEqual({"repo": str(self.repo.resolve())}, self.start()["answers"])

    def test_disguised_addresses_phones_urls_and_secrets_are_refused_in_every_answer_without_repeating_them(self):
        disguised = ("me＠example.org", "me%40example.org", "me (at) example (dot) org", "me at example dot org",
                     "HTTPS://example.org", "www.example.org", "090-1234-5678", "+81 90 1234 5678", "pw=abc")
        for key in ("name", "copyright_holder", "bundle", "package_name", "sku", "version", "build", "products",
                    "contact_public", "tester_count"):
            for value in disguised:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError) as caught:
                    self.start({key: value})
                self.assertNotIn(value, str(caught.exception))
                for part in ("example", "1234", "abc"):
                    self.assertNotIn(part, str(caught.exception).replace("com.example.app", ""))
        self.assertEqual({"repo": str(self.repo.resolve())}, self.start()["answers"])
        for name in ("Timer No.1", "@Home", "タイマー 2026"):
            with self.subTest(name=name):
                self.assertEqual(name, self.start({"name": name})["answers"]["name"])

    def test_the_id_comes_second_with_its_rules_shown_from_the_first_round(self):
        first = self.start()
        self.assertEqual(["android", "apple"], sorted({row["family"] for row in first["id_rules"]}))
        second = self.start({"platforms": "ios", "app_source": "new", "name": "Simple Timer"})
        self.assertEqual("ids", second["round"]["key"])
        self.assertEqual(["bundle"], [q["key"] for q in second["round"]["questions"]])
        self.assertEqual({"apple"}, {row["family"] for row in second["id_rules"]})
        self.assertIn("APPLE-BUNDLE-ID-CHARACTERS", [row["id"] for row in second["id_rules"]])

    def test_an_id_a_chosen_store_refuses_is_refused_with_the_reason_and_a_fix(self):
        self.start({"platforms": "ios,android", "app_source": "new", "name": "Simple Timer"})
        with self.assertRaises(ValueError) as caught:
            self.start({"bundle": "dev.storegatetest.simple_timer"})
        self.assertIn("Apple", str(caught.exception))
        self.assertIn("dev.storegatetest.simpletimer", str(caught.exception))
        self.assertNotIn("bundle", self.start()["answers"])
        self.start({"bundle": "dev.storegatetest.simpletimer"})

    def test_the_same_id_is_judged_per_chosen_store(self):
        for platforms, bundle, ok in (("android", "dev.store_gate.app", True), ("ios", "dev.store_gate.app", False),
                                      ("ios", "dev.store-gate.app", True), ("android", "dev.store-gate.app", False),
                                      ("android", "dev.1store.app", False), ("ios", "dev.1store.app", True)):
            with self.subTest(platforms=platforms, bundle=bundle):
                self.folder_reset()
                self.start({"platforms": platforms, "app_source": "new", "name": "Simple Timer"})
                if ok:
                    self.assertEqual(bundle, self.start({"bundle": bundle})["answers"]["bundle"])
                else:
                    with self.assertRaises(ValueError):
                        self.start({"bundle": bundle})

    def test_an_id_saved_before_the_rules_existed_blocks_registration_files(self):
        self.answer_all()
        with database(self.folder) as db:
            row = db.execute("SELECT data FROM settings WHERE id = ?", (guide.DRAFT_ID,)).fetchone()
            draft = json.loads(row["data"])
            draft["answers"]["bundle"] = "dev.storegatetest.simple_timer"
            save_config(db, "settings", draft)
        report = self.start()
        self.assertEqual("incomplete", report["state"])
        self.assertTrue(any("IDルール" in item for item in report["blockers"]))
        with self.assertRaises(ValueError):
            self.start(finish=True)

    def test_the_listing_file_labels_follow_the_audited_limits(self):
        import listing_copy
        pairs = {"apple": {"name": "name", "subtitle": "subtitle", "description": "description", "keywords": "keywords",
                           "promotional_text": "promotional_text"},
                 "google": {"name": "name", "short_description": "short_description", "full_description": "description"}}
        for store, platform in (("apple", "apple"), ("google", "android")):
            labels = dict(guide.LISTING_FIELDS[platform])
            for field, limit_key in pairs[store].items():
                with self.subTest(store=store, field=field):
                    self.assertIn(str(listing_copy.LIMITS[store][limit_key]), labels[field])
        # A changed limit changes the label: nothing is written twice.
        import importlib
        try:
            with patch.dict(listing_copy.LIMITS["apple"], {"keywords": 99}):
                self.assertIn("99バイト", dict(importlib.reload(guide).LISTING_FIELDS["apple"])["keywords"])
        finally:
            importlib.reload(guide)

    def test_adding_a_store_later_checks_the_name_and_the_languages_again(self):
        self.answer_all(platforms="android", name="T", bundle="dev.storegatetest.t", locales="ja,es-419")
        self.assertEqual("files_ready", self.start(finish=True)["state"])
        report = self.start({"platforms": "android,ios"})
        self.assertEqual("incomplete", report["state"])
        self.assertTrue(any(item.startswith(guide.FIELDS["name"]["title"]) for item in report["blockers"]))
        self.assertTrue(any(item.startswith(guide.FIELDS["locales"]["title"]) for item in report["blockers"]))
        with self.assertRaises(ValueError):
            self.start(finish=True)
        report = self.start({"name": "Timer", "locales": "ja,en-US"})
        self.assertFalse(any("選んだストアでは使えません" in item for item in report["blockers"]))

    def test_a_review_sign_in_gets_a_route_per_store_and_no_value_is_asked(self):
        plain = " ".join(step["text"] for step in self.answer_all()["procedures"])
        self.assertNotIn("LAUNCHTOWER_REVIEW_SIGNIN_NAME", plain)
        self.assertNotIn("LAUNCHTOWER_REVIEW_CONTACT_FIRST_NAME", plain)
        report = self.answer_all(app_access="required", contact_public="shared", contact_private="same", contact_ready="ready")
        self.assertTrue(any("LAUNCHTOWER_REVIEW_CONTACT_FIRST_NAME" in step["text"] for step in report["procedures"]))
        steps = report["procedures"]
        self.assertTrue(any(step["who"] == "person" and "審査用のアカウントを用意" in step["text"] for step in steps))
        apple = next(step for step in steps if "LAUNCHTOWER_REVIEW_SIGNIN_NAME" in step["text"])
        self.assertIn("パスワードは送るだけで読み戻さない", apple["text"])
        play = next(step for step in steps if "Sign-in details" in step["text"])
        self.assertEqual(("browser", "https://support.google.com/googleplay/android-developer/answer/15748846"),
                         (play["who"], play["official_page"]))
        self.assertFalse(any(item["key"].startswith("review_signin") for item in report.get("questions", [])))

    def test_every_console_step_names_who_does_it_and_the_agent_uses_the_browser(self):
        report = self.answer_all(pages_status="planned")
        who = {step["who"] for step in report["procedures"]}
        self.assertEqual({"browser", "person"}, who)
        browser = [step for step in report["procedures"] if step["who"] == "browser"]
        self.assertTrue(any("New App" in step["text"] for step in browser))
        self.assertTrue(any("Create app" in step["text"] for step in browser))
        for step in report["procedures"]:
            if any(word in step["text"] for word in ("契約", "規約", "発行", "承認", "加入")):
                self.assertEqual("person", step["who"], step["text"])
        self.assertEqual(len(report["procedures"]), len(report["your_tasks"]))
        self.assertTrue(all(task.startswith(("ブラウザ操作で進める：", "本人：")) for task in report["your_tasks"]))

    def test_bundle_must_be_confirmed_before_files_are_made(self):
        self.answer_all(bundle_confirm="no")
        self.assertEqual("incomplete", self.start()["state"])
        self.assertIn("変更できない前提", " ".join(self.start()["notes"]))

    def test_android_personal_account_shows_the_verified_wait_and_a_task(self):
        report = self.answer_all()
        ids = {item["id"]: item for item in report["waits"]}
        self.assertEqual("verified", ids["GOOGLE-PLAY-PERSONAL-CLOSED-TEST"]["state"])
        self.assertNotIn("GOOGLE-PLAY-ORGANIZATION-ACCOUNT", ids)
        self.assertTrue(any("12人" in task for task in report["your_tasks"]))
        self.assertTrue(any("Mac" in note for note in report["notes"]))
        self.assertTrue(any("公開リポジトリ" in note for note in report["notes"]))

    def test_finish_writes_files_without_registering_and_register_needs_finish_first(self):
        self.answer_all()
        with self.assertRaises(ValueError):
            self.start(register=True)
        result = self.start(finish=True)
        self.assertEqual("files_ready", result["state"])
        folder = Path(result["folder"])
        profile = json.loads((folder / "profile.json").read_text())
        self.assertEqual("simple-timer", profile["id"])
        self.assertEqual("appbundle", profile["targets"]["android"]["build_command"][2])
        self.assertEqual({"profile.json", "release-android-production.json", "release-android-closed.json",
                          "release-ios-production.json", "listing", "pack"}, {path.name for path in folder.iterdir()})
        with database(self.folder) as db:
            self.assertEqual([], db.execute("SELECT id FROM profiles").fetchall())

    def test_finish_links_an_empty_listing_folder_and_keeps_what_the_person_wrote(self):
        self.answer_all()
        result = self.start(finish=True)
        folder = Path(result["folder"])
        for name in ("release-ios-production.json", "release-android-production.json", "release-android-closed.json"):
            release = json.loads((folder / name).read_text())
            self.assertEqual((f"listing/{release['platform']}", "pack"), (release["metadata"], release["pack"]))
        self.assertEqual("", (folder / "listing/ios/ja/description.txt").read_text())
        self.assertEqual("", (folder / "listing/ios/review_information/notes.txt").read_text())
        self.assertTrue((folder / "listing/android/ja-JP/short_description.txt").is_file())
        self.assertFalse((folder / "listing/android/review_information").exists())
        self.assertFalse((folder / "listing/ios/apple_declarations.json").exists())
        self.assertIn("listing/ios/ja/name.txt", result["listing"]["created"])
        self.assertTrue(any("apple_declarations.json" in item for item in result["listing"]["not_covered"]))
        (folder / "listing/ios/ja/description.txt").write_text("書いた説明")
        again = self.start(finish=True)
        self.assertEqual("書いた説明", (folder / "listing/ios/ja/description.txt").read_text())
        self.assertEqual([], again["listing"]["created"])

    def test_registered_releases_point_at_the_listing_and_wait_for_images(self):
        self.answer_all()
        folder = Path(self.start(finish=True)["folder"])
        self.start(register=True)
        with database(self.folder) as db:
            release = json.loads(db.execute("SELECT data FROM releases WHERE id = ?",
                                            ("simple-timer/ios/1.0.0/1/production",)).fetchone()["data"])
            profile = json.loads(db.execute("SELECT data FROM profiles").fetchone()["data"])
            self.assertEqual(str((folder / "listing/ios").resolve()), release["metadata"])
            with patch("launchtower.git_source", return_value="src"), patch("launchtower.declaration_source", return_value="src"):
                checks = {item["name"]: item for item in snapshot(db, profile, release)[0]["checks"]}
        self.assertEqual("pending", checks["screenshots"]["state"])
        self.assertIn("image-manifest.json", checks["screenshots"]["message"])
        self.assertNotIn("size_classes", checks["screenshots"])

    def write_apple_pack(self, folder, shots):
        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

        entries = []
        for name, width, height in shots:
            data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                    + chunk(b"IDAT", zlib.compress((b"\0" + b"\xff" * width * 3) * height)) + chunk(b"IEND", b""))
            path = folder / "pack/02_images/screenshots/apple" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            entries.append({"file": str(path.relative_to(folder / "pack")), "width": width, "height": height,
                            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        manifest = folder / "pack/07_submission/image-manifest.json"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps({"images": entries}))

    def screenshots_check(self, answers=None, platform="ios"):
        with database(self.folder) as db:
            release = json.loads(db.execute("SELECT data FROM releases WHERE id = ?",
                                            (f"simple-timer/{platform}/1.0.0/1/production",)).fetchone()["data"])
            profile = json.loads(db.execute("SELECT data FROM profiles").fetchone()["data"])
            target = profile["targets"][platform]
            if answers:
                release["intake"] = {"identity": identity(target), "answers": answers, "submitted": answers}
            images, problems = inspect_images(release["pack"], platform, target["locales"], target["locales"][0],
                                              target.get("slots", {}))
            with patch("launchtower.git_source", return_value="src"), patch("launchtower.declaration_source", return_value="src"):
                check = {item["name"]: item for item in snapshot(db, profile, release)[0]["checks"]}["screenshots"]
        return images, problems, check

    def test_the_screenshots_check_reports_which_apple_size_each_image_is_without_changing_its_result(self):
        self.answer_all()
        folder = Path(self.start(finish=True)["folder"])
        self.start(register=True)
        self.write_apple_pack(folder, (("iphone/shot-01.png", 1290, 2796), ("iphone/shot-02.png", 1080, 1920),
                                       ("ipad/shot-01.png", 2048, 2732)))
        images, problems, check = self.screenshots_check()
        self.assertEqual(3, len(images))
        # The size report changes nothing; only the required sizes (no Dynamic Island medium image) add a problem.
        gaps = check["required_sizes"]["gaps"]
        self.assertEqual(1, len(gaps))
        self.assertIn("medium", gaps[0])
        self.assertEqual("blocked", check["state"])
        self.assertEqual("\n".join(problems + gaps), check["message"])
        rows = {(row["slot"], row["width"]): row for row in check["size_classes"]}
        self.assertEqual("APPLE-SHOT-IPHONE-DYNAMIC-ISLAND-LARGE", rows["iphone", 1290]["class"])
        self.assertEqual("rejected", rows["iphone", 1080]["state"])
        self.assertEqual(("APPLE-SHOT-IPAD-13", ["APPLE-SHOT-IPAD-129"]),
                         (rows["ipad", 2048]["class"], rows["ipad", 2048]["also"]))

    def test_the_required_apple_sizes_are_judged_from_the_pixel_size_of_each_image(self):
        self.answer_all()
        folder = Path(self.start(finish=True)["folder"])
        self.start(register=True)
        # A medium iPhone image in the large iPhone folder still counts: the folder name is not what is judged.
        self.write_apple_pack(folder, (("iphone/shot-01.png", 1179, 2556),))
        _, problems, check = self.screenshots_check()
        self.assertEqual(([], "pass", "pass"), (problems, check["state"], check["required_sizes"]["state"]))
        self.assertEqual("1 枚の掲載画像を照合しました。", check["message"])
        # Answered iPhone and iPad: the 13-inch iPad size is now missing and blocks.
        _, _, check = self.screenshots_check({"supported_devices": "both"})
        self.assertEqual("blocked", check["state"])
        self.assertIn('iPad 13" display', check["message"])
        # Answered iPhone only, with an iPad image: a warning, not a block.
        self.write_apple_pack(folder, (("iphone/shot-01.png", 1179, 2556), ("ipad/shot-01.png", 2064, 2752)))
        _, _, check = self.screenshots_check({"supported_devices": "phone"})
        self.assertEqual("pass", check["state"])
        self.assertTrue(check["required_sizes"]["warnings"])
        self.assertIn("iPadの画像があります", check["message"])

    def test_a_mac_release_is_judged_by_the_same_required_sizes_from_the_pixel_size(self):
        self.answer_all(platforms="android,ios,macos")
        folder = Path(self.start(finish=True)["folder"])
        self.start(register=True)
        # No picture yet: not started, as for iOS, and nothing is judged.
        _, _, check = self.screenshots_check(platform="macos")
        self.assertEqual("pending", check["state"])
        self.assertNotIn("required_sizes", check)
        # One of the four 16:10 sizes Apple lists for Mac meets the requirement.
        self.write_apple_pack(folder, (("mac/shot-01.png", 1440, 900),))
        images, problems, check = self.screenshots_check(platform="macos")
        self.assertEqual((1, [], "pass", "pass"), (len(images), problems, check["state"], check["required_sizes"]["state"]))
        self.assertEqual("APPLE-SHOT-MAC", check["size_classes"][0]["class"])
        # A size Apple does not list for Mac blocks, whatever the folder.
        self.write_apple_pack(folder, (("mac/shot-01.png", 1600, 1000),))
        _, _, check = self.screenshots_check(platform="macos")
        self.assertEqual(("blocked", "blocked"), (check["state"], check["required_sizes"]["state"]))
        self.assertIn("Macの必須サイズ「Mac」", check["message"])
        self.assertIn("1280×800", check["message"])
        # The Mac and the iPhone requirements are judged apart on one shared pack.
        self.write_apple_pack(folder, (("mac/shot-01.png", 1280, 800), ("iphone/shot-01.png", 1290, 2796)))
        _, _, mac = self.screenshots_check(platform="macos")
        _, _, ios = self.screenshots_check()
        self.assertEqual(("pass", "blocked"), (mac["state"], ios["state"]))
        self.assertIn("medium", ios["message"])
        self.assertNotIn("Mac", ios["message"])

    def test_declarations_asked_in_start_reach_the_release_checklist_and_the_apple_answers(self):
        report = self.answer_all(ugc="pending")
        self.assertTrue(any("申告が未定" in note and "投稿" in note for note in report["notes"]))
        folder = Path(self.start(finish=True)["folder"])
        profile = json.loads((folder / "profile.json").read_text())
        self.assertEqual("exempt", profile["targets"]["ios"]["declarations"]["encryption"])
        self.assertNotIn("encryption", profile["targets"]["android"]["declarations"])
        self.assertNotIn("ugc", profile["targets"]["ios"]["declarations"])
        self.start(register=True)
        with database(self.folder) as db:
            release = json.loads(db.execute("SELECT data FROM releases WHERE id = ?",
                                            ("simple-timer/ios/1.0.0/1/production",)).fetchone()["data"])
            profile = json.loads(db.execute("SELECT data FROM profiles").fetchone()["data"])
            target = profile["targets"]["ios"]
            fields = {item["key"]: item for item in checklist(release, target)["fields"]}
            self.assertEqual(("no", "prefilled"), (fields["ads"]["value"], fields["ads"]["state"]))
            self.assertEqual("missing", fields["ugc"]["state"])
            with patch("launchtower.git_source", return_value="src"), patch("launchtower.declaration_source", return_value="src"):
                checks = {item["name"]: item for item in snapshot(db, profile, release)[0]["checks"]}
            self.assertIn("ユーザーが投稿・共有する内容", checks["intake_production"]["message"])
            self.assertNotIn("広告", checks["intake_production"]["message"])
            answers, reasons = apple_answers(release, target)
            self.assertEqual({"usesNonExemptEncryption": False}, answers)
            self.assertIn("未回答", reasons["age_rating"])
            target["declarations"]["ugc"] = "no"
            answers, reasons = apple_answers(release, target)
            self.assertEqual({}, reasons)
            self.assertEqual("NONE", answers["ageRating"]["violenceRealistic"])
            self.assertEqual((False, False), (answers["ageRating"]["advertising"], answers["ageRating"]["userGeneratedContent"]))
            self.assertEqual(26, len(answers["ageRating"]))
            target["declarations"]["sensitive_content"] = "some"
            self.assertIn("apple_declarations.json", apple_answers(release, target)[1]["age_rating"])

    def test_changing_an_answer_after_finish_requires_finishing_again(self):
        self.answer_all()
        self.start(finish=True)
        self.start({"version": "1.0.1"})
        with self.assertRaises(ValueError):
            self.start(register=True)

    def test_register_creates_local_records_and_resume_stops_pointing_at_the_guide(self):
        self.answer_all()
        self.start(finish=True)
        result = self.start(register=True)
        self.assertEqual("registered", result["state"])
        self.assertIn("simple-timer/android/1.0.0/1/closed", result["releases"])
        with database(self.folder) as db:
            profile = fetch(db, "profiles", "simple-timer")
            self.assertEqual("dev.storegatetest.simpletimer", profile["targets"]["ios"]["bundle"])
            release = fetch(db, "releases", "simple-timer/ios/1.0.0/1/production")
            self.assertEqual("production", release["track"])

    def test_resume_without_an_id_mentions_an_unfinished_guide(self):
        self.start({"platforms": "ios"})
        with database(self.folder) as db:
            result = execute(self.folder, db, argparse.Namespace(command="resume", id=None, phase=None, prepare=False,
                                                               run=False, apply_drafts=False, build_missing=False,
                                                               upload_build=False, submit=False, store=False,
                                                               device=None, device_id=None))
        self.assertIn("初回ガイド", result["start"])

    def resume(self, identifier, **flags):
        with database(self.folder) as db:
            return execute(self.folder, db, argparse.Namespace(**{
                "command": "resume", "id": identifier, "phase": None, "prepare": False, "run": False, "apply_drafts": False,
                "build_missing": False, "upload_build": False, "submit": False, "store": False, "device": None,
                "device_id": None, **flags}))

    def test_resume_takes_an_app_id_and_names_the_versions_where_one_is_needed(self):
        self.answer_all(platforms="android", bundle="dev.storegatetest.simpletimer")
        self.start(finish=True)
        self.start(register=True)
        with database(self.folder) as db:
            versions = [row["id"] for row in db.execute("SELECT id FROM releases ORDER BY id")]
        self.assertTrue(versions and all(key.startswith("simple-timer/android/") for key in versions))
        # アプリIDだけを渡すと、そのアプリの版をまとめて照合する。
        self.assertEqual(versions, [row["id"] for row in self.resume("simple-timer")["releases"]])
        # 1つの版にしか使えない指定は、版のIDを添えて断る。
        with self.assertRaisesRegex(ValueError, "版のIDを指定してください: " + "、".join(versions)):
            self.resume("simple-timer", run=True, build_missing=True)
        with self.assertRaisesRegex(ValueError, "登録を確認してください。nothing.*list"):
            self.resume("nothing")
        with database(self.folder) as db, self.assertRaisesRegex(ValueError, "これはアプリのIDです。版のIDを指定してください: " + versions[0]):
            execute(self.folder, db, argparse.Namespace(command="approval-packet", id="simple-timer", action="submit", baseline=None))

    def test_one_store_is_told_without_the_other_stores_words(self):
        values = {"repo": str(self.repo), "platforms": "android", "app_source": "new", "name": "Simple Timer", "framework": "gradle",
                  "bundle": "dev.storegatetest.simpletimer", "bundle_confirm": "yes", "version": "1.0.0", "build": "1",
                  "default_language": "ja", "locales": "ja", "app_type": "app", "price_type": "free", "purchases": "no"}
        report = self.start(values)
        text = json.dumps({key: value for key, value in report.items() if key not in ("answers", "repair")}, ensure_ascii=False)
        for word in ("App Privacy", "App Store", "Apple", "Bundle ID"):
            self.assertNotIn(word, text, word)
        self.assertIn("Data safety", text)
        # ストアを選んだ後は、そのストアを「対象外」にする選択肢を出さない。
        for chosen, values_of in (("android", ["personal", "organization", "none"]), ("", ["personal", "organization", "none", "na"])):
            account = guide.recommended_pages(guide.FIELDS["play_account"], {"platforms": chosen} if chosen else {})
            self.assertEqual(values_of, [option["value"] for option in account["options"] if option["value"] != guide.PENDING])
        # 両方を選んだ人には、両方のストアの説明がそのまま出る。
        both = json.dumps(self.start({"platforms": "android,ios"}), ensure_ascii=False)
        self.assertIn("Data safety・App Privacy", both)

    def test_the_tasks_are_split_between_the_person_and_the_browser_work(self):
        report = self.start({"repo": str(self.repo), "platforms": "android", "app_source": "new", "name": "Simple Timer"})
        self.assertEqual(len(report["your_tasks"]), len(report["person_tasks"]) + len(report["agent_tasks"]))
        self.assertTrue(report["person_tasks"] and report["agent_tasks"])
        # 本人の作業には、エージェントが打つコマンド名を出さない。
        self.assertFalse([task for task in report["person_tasks"] if "`" in task])
        self.assertTrue(any("審査への提出と公開は、版ごとの承認のあと" in task for task in report["person_tasks"]))

    def test_every_state_keeps_the_keys_the_mac_app_decodes(self):
        top = {"state": str, "notes": list, "waits": list, "your_tasks": list, "blockers": list, "undecided": list, "next": str}

        def check(report):
            for key, kind in top.items():
                self.assertIsInstance(report[key], kind, key)
            for item in report["waits"]:
                for key in ("id", "title", "state", "message", "source_url"):
                    self.assertIsInstance(item[key], str, key)
            if report["round"]:
                for key in ("number", "of"):
                    self.assertIsInstance(report["round"][key], int)
                self.assertIsInstance(report["round"]["title"], str)
                for question in report["round"]["questions"]:
                    for key in ("key", "title", "hint"):
                        self.assertIsInstance(question[key], str, key)
                    for option in question["options"]:
                        self.assertIsInstance(option["value"], str)
                        self.assertIsInstance(option["label"], str)

        check(self.start())
        check(self.answer_all(version="pending"))
        self.answer_all()
        check(self.start())
        check(self.start(finish=True))
        check(self.start(register=True))


class SourceStateTests(unittest.TestCase):
    def git(self, *argv, cwd=None):
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", *argv],
                       cwd=cwd or self.repo, check=True, capture_output=True)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / "app"
        self.repo.mkdir()
        (self.repo / "a.txt").write_text("one")

    def committed(self):
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-qm", "first")

    def with_remote(self, url=None):
        bare = self.root / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        self.git("remote", "add", "origin", url or str(bare))
        return bare

    def state(self):
        return guide.source_state(self.repo)

    def test_each_stage_of_backup_is_told_apart(self):
        self.assertEqual("no_git", self.state()["state"])
        self.committed()
        self.assertEqual("no_remote", self.state()["state"])
        self.with_remote()
        (self.repo / "b.txt").write_text("two")
        self.assertEqual(("uncommitted", 1), (self.state()["state"], self.state()["count"]))
        self.git("add", "-A")
        self.git("commit", "-qm", "second")
        self.assertEqual("no_upstream", self.state()["state"])
        self.git("push", "-q", "-u", "origin", "main")
        self.assertEqual("ok", self.state()["state"])
        (self.repo / "c.txt").write_text("three")
        self.git("add", "-A")
        self.git("commit", "-qm", "third")
        self.assertEqual(("unpushed", 1), (self.state()["state"], self.state()["count"]))

    def test_a_remote_address_is_never_kept_or_shown(self):
        self.committed()
        self.with_remote("https://user:SECRETTOKEN@example.invalid/x.git")
        shown = repr([guide.source_state(self.repo), guide.SOURCE_MESSAGES])
        self.assertNotIn("SECRETTOKEN", shown)
        self.assertNotIn("example.invalid", shown)

    def test_a_missing_folder_or_git_error_never_raises(self):
        self.assertIn(guide.source_state(self.root / "none")["state"], ("no_git", "unknown"))

    def test_the_guide_warns_in_its_notes_until_the_source_is_pushed(self):
        values = {"repo": str(self.repo)}
        self.assertTrue(any("Git管理されていません" in note for note in guide.notes(values, 1)))
        self.committed()
        self.assertTrue(any("リモートが設定されていません" in note for note in guide.notes(values, 1)))
        self.with_remote()
        self.git("push", "-q", "-u", "origin", "main")
        self.assertFalse(set(guide.SOURCE_MESSAGES.values()) & set(guide.notes(values, 1)))
        self.assertEqual([], [note for note in guide.notes(values, 1) if "リモート" in note or "Git管理" in note])
        report = guide.report({"answers": {**values}})
        self.assertEqual("ok", report["source"]["state"])
        self.assertIsNone(guide.report({"answers": {}})["source"])


class StoreIdTests(unittest.TestCase):
    setUp = StartTests.setUp
    choose_folder = StartTests.choose_folder
    start = StartTests.start
    answer_all = StartTests.answer_all

    def registered(self):
        self.answer_all()
        self.start(finish=True)
        self.start(register=True)
        self.jar = Path(self.folder).parent / "bundletool.jar"
        self.jar.write_bytes(b"not a real jar")

    def ids(self, values=None):
        args = argparse.Namespace(command="store-ids", app="simple-timer",
                                  values_json=None if values is None else json.dumps(values))
        with database(self.folder) as db:
            return execute(self.folder, db, args)["store_ids"]

    def missing(self, platform):
        return {item["key"] for item in self.ids()["platforms"][platform]["missing"]}

    def test_guide_lists_missing_ids_with_where_to_find_them_and_no_values(self):
        self.registered()
        report = self.ids()
        self.assertIn("store_id", self.missing("ios"))
        self.assertIn("signer_sha256", self.missing("android"))
        self.assertNotIn("store_id", self.missing("android"))
        self.assertTrue(all(item["where"] for item in report["platforms"]["ios"]["missing"]))

    def test_filling_ids_updates_the_profile_and_keeps_saved_answers(self):
        self.registered()
        release = "simple-timer/ios/1.0.0/1/production"
        with database(self.folder) as db:
            execute(self.folder, db, argparse.Namespace(command="intake", id=release, revision=None,
                                                        answers_json=json.dumps({"first": "yes"})))
        result = self.ids({"ios": {"store_id": "1234567890", "team_id": "ABCDE12345"},
                           "android": {"play_console_developer_id": "111", "play_console_app_id": "222",
                                       "signer_sha256": ":".join(["AB"] * 32), "bundletool": str(self.jar),
                                       "provider": "my-play"}})
        self.assertIn(release, result["releases_updated"])
        self.assertNotIn("store_id", self.missing("ios"))
        with database(self.folder) as db:
            intake = execute(self.folder, db, argparse.Namespace(command="intake", id=release, revision=None,
                                                                 answers_json=None))["intake"]
            profile = fetch(db, "profiles", "simple-timer")
        first = next(item for item in intake["fields"] if item["key"] == "first")
        self.assertEqual(("yes", "saved"), (first["value"], first["state"]))
        self.assertEqual("1234567890", profile["targets"]["ios"]["store_id"])
        self.assertEqual("ABCDE12345", profile["targets"]["ios"]["team_id"])
        self.assertEqual("111", profile["targets"]["android"]["play_console_developer_id"])

    def test_values_that_look_like_secrets_urls_or_contacts_are_refused(self):
        self.registered()
        for values in ({"ios": {"store_id": "me@example.org"}}, {"ios": {"team_id": "https://example.org"}},
                       {"ios": {"issuer_id": "-----BEGIN PRIVATE KEY-----"}}, {"ios": {"p8": "x"}},
                       {"android": {"signer_sha256": "abc"}}, {"android": {"bundletool": "relative.jar"}},
                       {"android": {"bundletool": "/no/such/file.jar"}}, {"android": {"auth_env": "lower case"}},
                       {"windows": {"store_id": "1"}}, {}):
            with self.assertRaises(ValueError, msg=str(values)):
                self.ids(values)
        self.assertIn("store_id", self.missing("ios"))

    def test_an_id_that_is_already_set_is_never_changed_here(self):
        self.registered()
        self.ids({"ios": {"store_id": "1234567890"}})
        self.ids({"ios": {"store_id": "1234567890"}})
        with self.assertRaises(ValueError):
            self.ids({"ios": {"store_id": "9999999999"}})

    def test_output_keeps_the_keys_the_mac_app_decodes(self):
        self.registered()
        for report in (self.ids(), self.ids({"ios": {"store_id": "1234567890"}})):
            self.assertIsInstance(report["app"], str)
            for platform in report["platforms"].values():
                self.assertIsInstance(platform["set"], list)
                for item in platform["missing"]:
                    for key in ("key", "title", "where"):
                        self.assertIsInstance(item[key], str, key)
        updated = self.ids({"ios": {"team_id": "ABCDE12345"}})
        self.assertIsInstance(updated["releases_updated"], list)
        self.assertIsInstance(updated["next"], str)

    def test_preflight_stops_asking_for_the_filled_ids(self):
        self.registered()
        self.ids({"ios": {"store_id": "1234567890", "team_id": "ABCDE12345"}})
        with database(self.folder) as db:
            checks = execute(self.folder, db, argparse.Namespace(
                command="preflight", id="simple-timer/ios/1.0.0/1/production", store=False))["preflight"]["checks"]
        names = {item["name"]: item["state"] for item in checks}
        self.assertNotEqual("blocked", names["signing_inputs"])
        self.assertNotEqual("blocked", names["registration"])


if __name__ == "__main__":
    unittest.main()
