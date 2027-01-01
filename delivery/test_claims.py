"""Turns for the screen, the browsers and the devices, and the limit on heavy checks (claims.py)."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import claims
import launchtower
from cli_parser import build_parser


def app(number):
    return ({"id": f"app{number}-ios-1.0-1", "app": f"app{number}", "platform": "ios", "version": "1.0", "build": "1"},
            {"id": f"app{number}", "name": f"アプリ{number}", "targets": {"ios": {"bundle": f"com.example.app{number}", "store_id": f"10{number}"}}})


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        for patch in (mock.patch.dict(os.environ, {"LAUNCHTOWER_CLAIMS_DIR": str(self.folder / "claims"), "TMPDIR": str(self.folder)}),
                      mock.patch.object(claims, "idle_seconds", return_value=None), mock.patch.object(claims, "notify")):
            patch.start()
            self.addCleanup(patch.stop)

    def take(self, number, *uses, **more):
        return claims.take(*app(number), uses or ("browser:chrome",), "テスト", "下書きの確認", **more)

    def again(self, entry, **more):
        return claims.take(None, None, None, None, None, token=entry["token"], **more)

    def later(self, seconds):
        now = time.time() + seconds
        return mock.patch.object(claims.time, "time", return_value=now)


class TurnTest(Case):
    def test_one_at_a_time_in_order(self):
        one, two, three = self.take(1), self.take(2), self.take(3)
        self.assertEqual(["held", "waiting", "waiting"], [item["state"] for item in (one, two, three)])
        claims.release(one["token"])
        self.assertEqual("waiting", self.again(three)["state"])
        self.assertEqual("held", self.again(two)["state"])

    def test_different_things_run_together(self):
        self.assertEqual("held", self.take(1, "browser:chrome")["state"])
        self.assertEqual("held", self.take(2, "browser:builtin")["state"])
        self.assertEqual("held", self.take(3, "device:ABC")["state"])

    def test_all_or_nothing_so_two_never_wait_for_each_other(self):
        self.take(1, "browser:chrome")
        both = self.take(2, "mac-screen", "browser:chrome")
        self.assertEqual("waiting", both["state"])
        self.assertEqual("waiting", self.take(3, "mac-screen")["state"])

    def test_the_screen_waits_for_the_person(self):
        with mock.patch.object(claims, "idle_seconds", return_value=5.0):
            waiting = self.take(1, "mac-screen")
            self.assertEqual("waiting", waiting["state"])
            self.assertIn("本人がMacを使っています", waiting["reason"])
            claims.notify.assert_not_called()
            self.assertEqual("held", self.take(2, "browser:chrome")["state"])
            self.assertEqual("held", self.again(waiting, person_present=True)["state"])
            claims.notify.assert_called_once()

    def test_pause_stops_taking_and_checking(self):
        held = self.take(1)
        claims.pause(True)
        with self.assertRaisesRegex(ValueError, "止めています"):
            claims.check(held["token"], {"bundle": "com.example.app1"})
        self.assertEqual("waiting", self.take(2, "browser:builtin")["state"])
        self.assertEqual("held", self.take(3, "device:ABC")["state"])
        claims.pause(False)
        claims.check(held["token"], {"bundle": "com.example.app1"})

    def test_check_refuses_another_app_and_needs_an_id(self):
        held = self.take(1)
        self.assertEqual(["bundle", "version"], claims.check(held["token"], {"bundle": "com.example.app1", "version": "1.0"})["matched"])
        for seen in ({"bundle": "com.example.app2"}, {"store_id": "102"}, {"bundle": "com.example.app1", "build": "2"}):
            with self.assertRaisesRegex(ValueError, "違います"):
                claims.check(held["token"], seen)
        with self.assertRaisesRegex(ValueError, "--seen-bundle"):
            claims.check(held["token"], {"version": "1.0"})
        with self.assertRaisesRegex(ValueError, "順番が来ていません"):
            claims.check(self.take(2)["token"], {"bundle": "com.example.app2"})

    def test_a_silent_reader_is_passed_and_its_old_token_stops(self):
        old = self.take(1)
        with self.later(claims.SILENT_SECONDS + 5):
            self.assertEqual("held", self.take(2)["state"])
            with self.assertRaisesRegex(ValueError, "もう有効ではありません"):
                claims.check(old["token"], {"bundle": "com.example.app1"})

    def test_a_silent_writer_is_not_passed_until_the_store_was_read(self):
        old = self.take(1, writes=True)
        with self.assertRaisesRegex(ValueError, "使用中"):
            claims.clear(old["id"], "x")
        with self.later(claims.SILENT_SECONDS + 5):
            new = self.take(2)
            self.assertEqual("waiting", new["state"])
            self.assertIn("claim clear", new["reason"])
            with self.assertRaisesRegex(ValueError, "--checked"):
                claims.clear(old["id"], None)
            claims.clear(old["id"], "下書きのまま。入力は保存されていない")
            self.assertEqual("held", self.again(new)["state"])

    def test_answering_keeps_the_turn(self):
        held = self.take(1)
        with self.later(claims.SILENT_SECONDS - 10):
            claims.check(held["token"], {"bundle": "com.example.app1"})
        with self.later(claims.SILENT_SECONDS + 100):
            self.assertEqual("waiting", self.take(2)["state"])

    def test_a_waiter_that_left_does_not_block(self):
        one = self.take(1)
        self.take(2)
        with self.later(claims.SILENT_SECONDS - 10):
            claims.check(one["token"], {"bundle": "com.example.app1"})
        with self.later(claims.SILENT_SECONDS + 5):
            three = self.take(3)
            claims.release(one["token"])
            self.assertEqual("held", self.again(three)["state"])

    def test_list_hides_the_token_and_makes_no_folder(self):
        self.assertEqual({"paused": False, "entries": []}, claims.listing())
        self.assertFalse((self.folder / "claims").exists())
        held = self.take(1)
        self.assertNotIn(held["token"], json.dumps(claims.listing()))
        self.assertEqual(0o600, (self.folder / "claims/claims.json").stat().st_mode & 0o777)

    def test_an_unreadable_book_is_not_an_empty_one(self):
        self.take(1)
        (self.folder / "claims/claims.json").write_text("{")
        with self.assertRaisesRegex(ValueError, "読めません"):
            self.take(2)

    def test_names(self):
        for uses in ((), ("screen",), ("browser:",), ("device:a b",)):
            with self.assertRaises(ValueError):
                claims.take(*app(1), uses, "a", "b")
        with self.assertRaises(ValueError):
            claims.take(*app(1), ("mac-screen",), "", "b")

    def test_many_processes_give_one_turn(self):
        code = ("import sys,claims;claims.idle_seconds=lambda:None;n=sys.argv[1];"
                "r={'id':n,'app':n,'platform':'ios','version':'1','build':'1'};"
                "print(claims.take(r,{'name':n,'targets':{'ios':{}}},['browser:chrome'],'a','b')['state'])")
        runs = [subprocess.Popen([sys.executable, "-B", "-c", code, str(n)], cwd=Path(claims.__file__).parent, stdout=subprocess.PIPE, text=True)
                for n in range(6)]
        states = [run.communicate(timeout=60)[0].strip() for run in runs]
        self.assertEqual(["held"] + ["waiting"] * 5, sorted(states))


class DeviceTest(Case):
    def test_two_captures_of_one_device(self):
        with claims.device("UDID-1"):
            with self.assertRaisesRegex(ValueError, "ほかの撮影"):
                with claims.device("udid-1"):
                    pass
            with claims.device("UDID-2"):
                pass
        with claims.device("UDID-1"):
            pass

    def test_a_device_that_an_agent_holds(self):
        held = self.take(1, "device:UDID-1")
        with self.assertRaisesRegex(ValueError, "アプリ1"):
            with claims.device("UDID-1"):
                pass
        with claims.device("UDID-1", held["token"]):
            pass

    def test_the_command_guards_the_device(self):
        args = build_parser().parse_args(["--workspace", str(self.folder), "device-capture", "shot", "--device", "UDID-1", "--out", str(self.folder / "a.png")])
        with claims.device("UDID-1"), mock.patch.object(launchtower.device_capture, "shot") as shot:
            with self.assertRaisesRegex(ValueError, "ほかの撮影"):
                launchtower.execute(self.folder, None, args)
            shot.assert_not_called()


class AuditTurnTest(Case):
    def test_no_more_than_the_slots_and_everyone_gets_a_turn(self):
        running, most, waited, gate = [], [], [], threading.Lock()

        def work():
            with claims.audit_turn(lambda: waited.append(1)):
                with gate:
                    running.append(1)
                    most.append(len(running))
                time.sleep(0.1)
                with gate:
                    running.pop()
        threads = [threading.Thread(target=work) for _ in range(5)]
        for item in threads:
            item.start()
        for item in threads:
            item.join(30)
        self.assertEqual(5, len(most))
        self.assertEqual(claims.AUDIT_SLOTS, max(most))
        self.assertTrue(waited)

    def test_it_stops_waiting_with_words(self):
        with claims.audit_turn(), claims.audit_turn(), mock.patch.object(claims, "AUDIT_WAIT_SECONDS", 0):
            with self.assertRaisesRegex(ValueError, "点検が終わらず"):
                with claims.audit_turn():
                    pass


class CommandTest(Case):
    def run_command(self, *words):
        return launchtower.run_parsed(build_parser().parse_args(["--workspace", str(self.folder / "ws"), "claim", *words]))

    def test_it_goes_through_the_command_line(self):
        (self.folder / "ws").mkdir()
        release, profile = app(1)
        with launchtower.database(self.folder / "ws") as db, db:
            db.execute("INSERT INTO profiles VALUES (?, ?)", (profile["id"], json.dumps(profile)))
        with mock.patch.object(launchtower, "fetch", side_effect=lambda db, table, key: release if table == "releases" else profile):
            code, answer = self.run_command("take", release["id"], "--use", "browser:chrome", "--by", "テスト", "--for", "確認")
        self.assertEqual((0, "held"), (code, answer["claim"]["state"]))
        token = answer["claim"]["token"]
        self.assertEqual(1, self.run_command("check", "--token", token, "--seen-bundle", "com.example.other")[0])
        self.assertEqual(0, self.run_command("check", "--token", token, "--seen-bundle", "com.example.app1")[0])
        self.assertEqual(1, len(self.run_command("list")[1]["claim"]["entries"]))
        self.assertEqual(0, self.run_command("release", "--token", token)[0])
        self.assertTrue(self.run_command("pause")[1]["claim"]["paused"])
        self.assertFalse(self.run_command("unpause")[1]["claim"]["paused"])


class TwoRegistrationsTest(Case):
    def start(self, *words):
        return launchtower.run_parsed(build_parser().parse_args(["--workspace", str(self.folder / "ws"), "start", *words]))

    def test_an_answer_never_lands_on_the_other_app(self):
        folders = []
        for name in ("one", "two"):
            (self.folder / name).mkdir()
            folders.append(str(self.folder / name))
        for path in folders:
            code, answer = self.start("--answers-json", json.dumps({"repo": path, "platforms": "ios"}))
            self.assertEqual(0, code, answer)
        code, answer = self.start("--answers-json", json.dumps({"name": "One"}))
        self.assertEqual(1, code)
        self.assertIn("複数あります", answer["error"])
        code, answer = self.start("--answers-json", json.dumps({"repo": folders[0], "name": "One"}))
        self.assertEqual(0, code, answer)
        self.assertEqual(Path(folders[0]).resolve(), Path(answer["start"]["repo_path"]).resolve())

    def test_a_short_wait_instead_of_a_refusal(self):
        path = self.folder / "x.lock"
        entered = threading.Event()

        def hold():
            with launchtower.lock(path):
                entered.set()
                time.sleep(0.3)
        thread = threading.Thread(target=hold)
        thread.start()
        entered.wait(5)
        with launchtower.patient_lock(path):
            pass
        thread.join()
        with launchtower.lock(path), self.assertRaisesRegex(ValueError, "実行中"):
            with launchtower.patient_lock(path, seconds=0):
                pass


if __name__ == "__main__":
    unittest.main()
