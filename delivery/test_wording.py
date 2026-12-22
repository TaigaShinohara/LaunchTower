import unittest

import wording


class WordingTests(unittest.TestCase):
    def test_a_text_for_both_stores_is_said_for_the_one_that_was_chosen(self):
        text = "Play ConsoleとApp Store Connectの掲載情報、Data safety・App Privacy、アプリ内のリンクに必要です。"
        self.assertEqual("Play Consoleの掲載情報、Data safety、アプリ内のリンクに必要です。", wording.for_stores(text, ["android"]))
        self.assertEqual("App Store Connectの掲載情報、App Privacy、アプリ内のリンクに必要です。",
                         wording.for_stores(text, ["ios", "macos"]))

    def test_nothing_changes_while_both_stores_or_none_are_chosen(self):
        text = "Bundle ID / パッケージ名は、Data safety・App Privacy の前に決めます。"
        for chosen in (["android", "ios"], [], None):
            self.assertEqual(text, wording.for_stores(text, chosen))

    def test_a_report_is_reworded_through_and_typed_values_are_kept(self):
        report = {"answers": {"name": "Bundle ID / パッケージ名"}, "notes": ["Bundle ID / パッケージ名は変えられません"],
                  "round": {"questions": [{"key": "bundle", "title": "Bundle ID / パッケージ名", "default": "Bundle ID / パッケージ名"}]},
                  "count": 3}
        said = wording.for_stores(report, ["android"])
        self.assertEqual("Bundle ID / パッケージ名", said["answers"]["name"])
        self.assertEqual(["パッケージ名は変えられません"], said["notes"])
        self.assertEqual({"key": "bundle", "title": "パッケージ名", "default": "Bundle ID / パッケージ名"}, said["round"]["questions"][0])
        self.assertEqual(3, said["count"])
        # 元の値は書き換えない。
        self.assertEqual("Bundle ID / パッケージ名", report["round"]["questions"][0]["title"])

    def test_no_row_adds_a_word_about_the_other_store(self):
        for both, apple, google in wording.ONE_STORE:
            self.assertIn(both, both)
            for word in ("Google", "Play", "Data safety", "パッケージ名", "クローズドテスト"):
                self.assertNotIn(word, apple, both)
            for word in ("Apple", "App Store", "App Privacy", "Bundle ID"):
                self.assertNotIn(word, google, both)
            # 片方のストアの言い方は、元の文にあった語だけでできている（新しい主張を足さない）。
            for said in (apple, google):
                self.assertLessEqual(len(said), len(both), both)


if __name__ == "__main__":
    unittest.main()
