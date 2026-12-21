import argparse
import unittest

from launchtower import capture_history, database, execute
import test_device_import


class CaptureHistoryTests(unittest.TestCase):
    setUp = test_device_import.CommandTests.setUp
    start = test_device_import.CommandTests.start
    shot = test_device_import.CommandTests.shot
    run_import = test_device_import.CommandTests.run_import

    def action(self, action, **kwargs):
        args = argparse.Namespace(command="device-capture", device_action=action, id=self.release, **kwargs)
        with database(self.folder) as db:
            return execute(self.folder, db, args)["device_capture"]

    def test_history_does_not_infer_review_from_a_pack(self):
        self.shot("01.png")
        self.run_import()
        self.assertEqual([], self.action("history")["history"])
        original = (self.capture / "01.png").read_bytes()
        row = self.action("record", source=self.capture, locale="ja", locale_map=None, slot="iphone")["history"][0]
        self.assertEqual(("iphone", "ja", "shoot"), (row["slot"], row["locale"], row["stage"]))
        token = self.run_import()["review"]["value"]
        self.run_import(record_only=True, reviewed=token)
        self.assertEqual(["look", "shoot"], [r["stage"] for r in self.action("history")["history"]])
        self.run_import(reviewed=token)
        self.assertEqual(["import", "look", "shoot"], [r["stage"] for r in self.action("history")["history"]])
        self.shot("01.png", seed=7)
        with self.assertRaises(ValueError):
            self.run_import(record_only=True, reviewed=token)
        restored = self.root / "restored.png"
        self.action("restore", event=row["event"], out=restored)
        self.assertEqual(original, restored.read_bytes())
        with self.assertRaises(ValueError):
            self.action("restore", event=row["event"], out=restored)
        with database(self.folder) as db:
            self.assertEqual([], capture_history(db, {"id": self.release.replace("/1/", "/2/")}))

    def test_tablet_and_phone_backups_are_separate(self):
        self.shot("ja/01.png", size="ipad")
        self.shot("en-US/01.png", size="ipad")
        records = self.action("record", source=self.capture, locale=None, locale_map=None, slot="ipad")["history"]
        self.assertEqual({("ja", "ipad"), ("en-US", "ipad")}, {(r["locale"], r["slot"]) for r in records})
        with open(records[0]["backup"], "wb") as stream:
            stream.write(b"broken")
        with self.assertRaisesRegex(ValueError, "退避画像"):
            self.action("restore", event=records[0]["event"], out=self.root / "copy.png")
