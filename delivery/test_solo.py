"""The next version of a published iOS app, carried by scripts and a person's answers only. The store is simulated
(`test_fake_app_store`); nothing here reaches the network, a real account or a real build."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test_fake_app_store import FakeAppStore
import audit_text
import intake
from launchtower import run as launchtower_run
from launchtower import ROOT, Blocked, database, execute, fetch, save_config, snapshot
from ledger import finding, now, record
import solo
import stores
import update as updating
from workflow import CHECK_LABELS
from test_android_capture import real_png
from test_owner_auth import simulated_owner

APP = "shelf"
OLD, NEW = ("1.1.1", "113"), ("1.1.2", "114")
PBXPROJ = """// !$*UTF8*$!
{
\tobjects = {
\t\tA1 = {
\t\t\tbuildSettings = {
\t\t\t\tCURRENT_PROJECT_VERSION = 113;
\t\t\t\tINFOPLIST_FILE = App/Info.plist;
\t\t\t\tIPHONEOS_DEPLOYMENT_TARGET = 17.0;
\t\t\t\tMARKETING_VERSION = 1.1.1;
\t\t\t\tPRODUCT_BUNDLE_IDENTIFIER = org.example.shelf;
\t\t\t\tTARGETED_DEVICE_FAMILY = 1;
\t\t\t};
\t\t};
\t};
}
"""
PLIST = ('<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict><key>CFBundleShortVersionString</key><string>$(MARKETING_VERSION)</string>'
         '<key>CFBundleVersion</key><string>$(CURRENT_PROJECT_VERSION)</string><key>ITSAppUsesNonExemptEncryption</key><false/></dict></plist>\n')
TEXTS = {"name": "本棚", "subtitle": "本を並べる", "description": "持っている本を本棚の形に並べて、読み終えた日を残せます。", "keywords": "本棚,読書,蔵書",
         "promotional_text": "本を並べて眺められます。", "support_url": "https://shelf.invalid/support", "privacy_url": "https://shelf.invalid/privacy",
         "release_notes": "はじめての公開です。"}
DECLARATIONS = {"ads": "no", "data": "local", "regulated": "none", "age": "general", "sensitive_content": "none", "ugc": "no", "ai": "no",
                "account_creation": "no", "rights": "owned", "app_access": "na", "encryption": "exempt"}


def git(repo, *argv):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.com", "-c", "commit.gpgsign=false", *argv],
                   check=True, capture_output=True)


class World(unittest.TestCase):
    """A published app on a simulated store, and a person who only reads the sheet and answers it."""

    def setUp(self):
        self.owner = simulated_owner(self)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.make()

    def open(self):
        context = database(self.folder)
        self.db = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)

    def make(self):
        self.folder, self.app = self.root / "ledger", self.root / "app"
        self.folder.mkdir()
        (self.app / "App").mkdir(parents=True)
        (self.app / "Shelf.xcodeproj").mkdir()
        (self.app / "Shelf.xcodeproj/project.pbxproj").write_text(PBXPROJ)
        (self.app / "App/Info.plist").write_text(PLIST)
        (self.app / "App/Shelf.swift").write_text(
            "import SwiftUI\nlet privacyPolicy = \"https://shelf.invalid/privacy\"\nstruct Shelf: View { var body: some View { Text(\"本棚\") } }\n")
        git(self.app, "init", "-q")
        git(self.app, "add", ".")
        git(self.app, "commit", "-qm", "1.1.1")
        git(self.app, "tag", "v1.1.1")
        self.open()
        listing, pack = self.root / "listing", self.root / "images"
        (listing / "ja").mkdir(parents=True)
        for name, text in TEXTS.items():
            (listing / "ja" / f"{name}.txt").write_text(text + "\n")
        (listing / "review_information").mkdir()
        (listing / "review_information/notes.txt").write_text(
            "目的: 持っている本を並べて読書の記録を残すアプリです。\n手順: 右上の追加ボタンで本を追加します。ログインは不要です。\n"
            "録画: 操作の動画を添付しています。\n外部サービス: 使っていません。\n地域による違い: ありません。\n規制の対象: 該当しません。\n")
        self.write_pack(pack)
        target = {"platform": "ios", "bundle": "org.example.shelf", "store_id": "42", "locales": ["ja"], "build_method": "xcode", "auth_env": "TEST_ASC",
                  "issuer_id": "issuer", "transporter_key_id": "KEY", "categories": ["PRODUCTIVITY"], "copyright_holder": "Fixture",
                  "declarations": DECLARATIONS, "public_pages": "existing", "public_pages_status": "live"}
        self.profile = {"id": APP, "name": "本棚", "repo": str(self.app), "targets": {"ios": target}}
        save_config(self.db, "profiles", self.profile)
        self.parent = {"id": f"{APP}/ios/1.1.1/113/production", "app": APP, "platform": "ios", "version": "1.1.1", "build": "113", "track": "production",
                       "first": False, "regions": ["JP"], "price": "free", "purchases": False, "publication": "manual", "metadata": str(listing),
                       "pack": str(pack), "registration_identity": intake.identity(target)}
        intake.save_answers(self.parent, target, {**DECLARATIONS, "support": "reply", "account_setup": "ready", "supported_devices": "phone", "public_support": "configured",
                                                  "iphone": "available", "tester_group": "self", "delivery_method": "direct",
                                                  "test_plan": "iPhone: 本を追加する"}, now())
        save_config(self.db, "releases", self.parent)
        self.store = FakeAppStore("42", "org.example.shelf")
        first = self.store.publish_first(*OLD, {key: TEXTS[name] for key, name in (
            ("description", "description"), ("keywords", "keywords"), ("promotionalText", "promotional_text"), ("supportUrl", "support_url"))})
        self.first_version = first
        self.builds_made = 0
        self.patches()
        execute(self.folder, self.db, argparse.Namespace(command="verify-publication", id=self.parent["id"]))

    def write_pack(self, pack, shade=None):
        place = pack / "02_images/screenshots/apple/iphone-medium/ja"
        place.mkdir(parents=True, exist_ok=True)
        rows = []
        for order in (1, 2, 3):
            data = real_png(1206, 2622, shade=(shade or 0) + order * 20)
            (place / f"shot-{order}.png").write_bytes(data)
            rows.append({"file": f"02_images/screenshots/apple/iphone-medium/ja/shot-{order}.png", "width": 1206, "height": 2622, "bytes": len(data),
                         "sha256": hashlib.sha256(data).hexdigest(), "locale": "ja", "order": order})
        (pack / "07_submission").mkdir(exist_ok=True)
        (pack / "07_submission/image-manifest.json").write_text(json.dumps({"images": rows}))

    def patches(self):
        def request(client, path, method="GET", data=None, params=None, *, media=None):
            return self.store.request(path, method, data, params, media=media)

        def build(db, profile, release, folder):
            self.builds_made += 1
            path = self.folder / f"{release['build']}-{self.builds_made}.ipa"
            path.write_bytes(f"{release['version']} {release['build']} {solo.code_digest(self.app)}".encode())
            release["artifact"] = str(path)
            save_config(db, "releases", release)
            return {"artifact": str(path)}

        def artifact(target, release, db=None, memo=None):
            path = release.get("artifact")
            if not path or not Path(path).exists():
                return finding("artifact", "pending", "署名済み成果物を登録するかビルドしてください。")
            return finding("artifact", "pass", "署名済み", sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(), format=".ipa")

        def transporter(adapter, path):
            self.store.uploaded(*path.read_text().split(" ")[:2])
            return ["true"]

        def run(command, *rest, **fields):
            # The listing audit is the real one; only the visit to the two public pages is left out.
            return launchtower_run([part for part in command if part != "--check-urls"], *rest, **fields)

        for patched in (patch("launchtower.run", side_effect=run), patch("stores.Client._request", request), patch.dict("os.environ", {"TEST_ASC": "fixture"}),
                        patch("launchtower.build", side_effect=build), patch("launchtower.artifact_status", side_effect=artifact),
                        patch("stores.Apple.transporter", transporter), patch("launchtower.transporter_problem", return_value=""),
                        patch("stores.apple_storefront", side_effect=lambda app, bundle, platform, region: self.store.storefront(region)),
                        # Whether this Mac holds a distribution certificate is not what these tests are about.
                        patch("apple_signing.checks", return_value=[]),
                        patch("launchtower.device_inventory", return_value=None), patch("launchtower.build_readiness", return_value=[]),
                        patch("launchtower.wait_for_host"), patch("launchtower.capacity_checks", return_value=[])):
            patched.start()
            self.addCleanup(patched.stop)

    # ---- what the person can do

    def solo(self, identifier=APP, **fields):
        return execute(self.folder, self.db, argparse.Namespace(**{
            "command": "solo", "id": identifier, "run": False, "to_store": False, "answers_json": None, "wait": None, **fields}))["solo"]

    def reply(self, page, choose=None, only=None):
        """Answer what the sheet shows, with the first choice unless `choose` says otherwise."""
        answers = {}
        for item in page["questions"]:
            if only and item["id"] not in only:
                continue
            value = (choose or {}).get(item["id"])
            if value is None:
                value = item["options"][0]["value"] if item["options"] else item.get("value") or "・並べ替えを速くしました。"
            answers[item["id"]] = {"value": value, "stamp": item["stamp"], "points": [point["id"] for point in item["points"]],
                                   "note": "内容を読んで確かめた理由" if value in item["note_for"] else ""}
        return self.solo(page["release"] or page["app"], answers_json=json.dumps(answers, ensure_ascii=False))

    def go_on(self, page=None):
        return self.solo((page or {}).get("release") or APP, run=True, to_store=True)

    def approve(self, page):
        release, action = page["approval"]["release"], page["approval"]["action"]
        call = lambda **fields: execute(self.folder, self.db, argparse.Namespace(**{  # noqa: E731
            "command": action, "id": release, "approve": None, "save_approval": None, "use_approval": False, **fields}))
        return call(approve=call()["confirmation"])

    def begin(self, **choose):
        return self.reply(self.solo(), choose)

    def until(self, phase, page=None, limit=12, choose=None):
        """Answer and press "go on" until the sheet reaches a phase."""
        page = page or self.solo()
        for _ in range(limit):
            if page["phase"] == phase:
                return page
            if page["questions"]:
                page = self.reply(page, choose)
            else:
                self.store.processed()
                page = self.go_on(page)
        self.fail(f"{phase} に届かない: " + json.dumps({key: page[key] for key in ("phase", "headline", "problems", "waiting", "later")}, ensure_ascii=False, indent=1)
                  + "\n" + "\n".join(item["id"] for item in page["questions"]))

    def release(self):
        return fetch(self.db, "releases", f"{APP}/ios/{NEW[0]}/{NEW[1]}/production")

    def checks(self):
        state, _ = snapshot(self.db, fetch(self.db, "profiles", APP), self.release())
        return {item["name"]: item for item in state["checks"]}


class WholeUpdateTests(World):
    def test_an_update_goes_from_its_registration_to_its_publication_with_answers_only(self):
        notes = next(item for item in self.solo()["questions"] if item["id"] == "notes:ja")
        self.assertIn("・不具合を直しました。", notes["starters"])
        self.assertNotIn("value", notes)  # Offered, never filled in.
        page = self.begin()
        self.assertEqual("work", page["phase"])
        page = self.until("approve", page)
        self.assertEqual("submit", page["approval"]["action"])
        self.approve(page)
        self.assertEqual("WAITING_FOR_REVIEW", self.store.version(NEW[0])["state"])
        # Opened again before the store is read: the same approval is not offered twice.
        again = self.solo(page["release"])
        self.assertEqual(("waiting", None, True), (again["phase"], again["approval"], again["can_run"]))
        self.assertEqual("waiting", self.go_on(page)["phase"])
        self.store.review(NEW[0], "approved")
        page = self.go_on(page)
        self.assertEqual(("approve", "publish"), (page["phase"], page["approval"]["action"]))
        self.approve(page)
        self.assertEqual({"version": NEW[0], "build": NEW[1]}, self.store.published_as)
        self.assertEqual(("waiting", None), (self.solo(page["release"])["phase"], self.solo(page["release"])["approval"]))
        page = self.go_on(page)
        self.assertEqual("done", page["phase"])



class Ready(World):
    """Every test starts where the whole flow has reached the submission, from a copy made once for the class."""
    made = None

    @classmethod
    def setUpClass(cls):
        if Ready.made is None:
            Ready.made = True
            Ready.make_once()

    @classmethod
    def make_once(cls):
        cls.maker = World()
        cls.maker.setUp()
        try:
            cls.maker.until("approve", cls.maker.begin())
            cls.maker.db.commit()
            cls.kept = Path(tempfile.mkdtemp())
            unittest.addModuleCleanup(shutil.rmtree, cls.kept)
            shutil.copytree(cls.maker.root, cls.kept / "world", symlinks=True)
            cls.root, cls.kept_store, cls.profile = cls.maker.root, copy.deepcopy(cls.maker.store), cls.maker.profile
        finally:
            cls.maker.doCleanups()

    def setUp(self):
        self.owner = simulated_owner(self)
        shutil.copytree(self.kept / "world", self.root, symlinks=True)
        self.addCleanup(shutil.rmtree, self.root)
        self.folder, self.app = self.root / "ledger", self.root / "app"
        self.store, self.builds_made = copy.deepcopy(self.kept_store), 1
        self.open()
        self.patches()

    @property
    def new(self):
        return self.store.version(NEW[0])

    def refused(self, words=""):
        """Neither the button nor the next run gets this version to the review."""
        page = self.solo(self.release()["id"])
        if page["phase"] == "approve":
            with self.assertRaises(ValueError):
                self.approve(page)
        self.assertNotIn("WAITING_FOR_REVIEW", [row["state"] for row in self.store.versions.values()])
        page = self.go_on(page)
        self.assertEqual("work", page["phase"], page["headline"])
        self.assertTrue(page["problems"] or page["questions"])
        self.assertFalse(any(row["state"] == "WAITING_FOR_REVIEW" for row in self.store.versions.values()))
        self.assertIn(words, json.dumps([page["problems"], page["questions"]], ensure_ascii=False))
        return page


class SabotageStoreTests(Ready):
    """Something that is not what the person agreed to always stops the submission."""
    def test_the_copy_is_ready(self):
        self.assertEqual("approve", self.solo(self.release()["id"])["phase"])

    def test_a_picture_that_is_not_ours(self):
        last = [row for row in self.store.placements.values() if row["localization"] in self.new["localizations"]][-1]
        other = self.store.new("i")
        self.store.images[other] = {**copy.deepcopy(self.store.images[last["image"]]), "id": other}
        self.store.images[other]["attributes"]["referenceName"] = "other.png"
        last["image"] = other
        self.refused()

    def test_a_text_that_is_not_ours(self):
        next(iter(self.new["localizations"].values()))["attributes"]["description"] = "べつの説明"
        self.refused()

    def test_another_build(self):
        self.new["build"] = self.store.add_build(NEW[0], "999")
        self.refused()

    def test_another_price(self):
        self.store.price = "300"
        self.refused("無料")

    def test_another_country(self):
        self.store.territories["USA"] = True
        self.refused("US")

    def test_an_unanswered_age_rating(self):
        self.store.rating["gambling"] = None
        self.refused("年齢制限")

    def test_a_reading_that_fails(self):
        self.store.broken = "appPriceSchedule"
        self.refused()


class ChangeAfterAnswerTests(Ready):
    def test_the_app_changes_after_the_answers(self):
        (self.app / "App/Shelf.swift").write_text("import SwiftUI\nlet privacyPolicy = \"https://shelf.invalid/privacy\"\nlet changed = 1\n")
        self.refused()

    def test_the_listing_changes_after_the_answers(self):
        (Path(self.release()["metadata"]) / "ja/description.txt").write_text("別の説明に変えた本棚のアプリです。\n")
        self.refused()

    def test_a_problem_answer_stops(self):
        record(self.db, self.release(), "solo:listing_truth", "", "problem", {})
        self.assertNotEqual("approve", self.solo(self.release()["id"])["phase"])



class RejectionTests(Ready):
    def setUp(self):
        super().setUp()
        self.approve(self.solo(self.release()["id"]))
        self.store.review(NEW[0], "rejected")
        self.page = self.go_on({"release": self.release()["id"]})

    def test_a_fix_of_the_app_makes_a_new_build_and_goes_back_to_the_review(self):
        self.assertEqual(["rebuild"], [item["id"] for item in self.page["questions"]])
        (self.app / "App/Shelf.swift").write_text("import SwiftUI\nlet privacyPolicy = \"https://shelf.invalid/privacy\"\nlet fixed = 1\n")
        page = self.reply(self.solo(self.page["release"]))
        self.assertEqual((NEW[0], "115"), (page["version"], page["build"]))
        self.assertIn("CURRENT_PROJECT_VERSION = 115;", (self.app / "Shelf.xcodeproj/project.pbxproj").read_text())
        self.assertEqual(["intake-same"], [item["id"] for item in page["questions"]])
        page = self.reply(page)
        asked = {item["id"] for item in page["questions"]}
        self.assertIn("secure_storage", asked)  # the source has changed
        self.assertNotIn("membership", asked)  # nothing it was about has changed
        fixed = {"reject-guideline": "2.1", "reject-fixed": "起動時に止まる所を直した。"}
        page = self.until("approve", self.reply(page, fixed), choose=fixed)
        self.approve(page)
        self.assertEqual("WAITING_FOR_REVIEW", self.new["state"])
        self.assertEqual("115", self.store.builds[self.new["build"]]["build"])

    def test_a_reply_without_a_new_build(self):
        page = self.reply(self.page, {"rebuild": "keep"})
        self.assertEqual(["reject-guideline"], [item["id"] for item in page["questions"]])
        page = self.reply(page, {"reject-guideline": "2.3.3"})
        self.assertIn("2.3.3", json.dumps(page["questions"], ensure_ascii=False))
        page = self.until("approve", self.reply(page, {"reject-fixed": "画像の説明を直した。"}))
        self.approve(page)
        self.assertEqual("WAITING_FOR_REVIEW", self.new["state"])


class AnswerTests(Ready):
    def test_an_answer_read_before_a_change_is_refused(self):
        (Path(self.release()["metadata"]) / "ja/description.txt").write_text("別の説明に変えた本棚のアプリです。\n")
        page = self.solo(self.release()["id"])
        item = page["questions"][0]
        answer = {"value": "ok", "stamp": "old", "points": [], "note": ""}
        with self.assertRaisesRegex(ValueError, "変わりました"):
            self.solo(page["release"], answers_json=json.dumps({item["id"]: answer}))

    def test_an_answer_without_its_points_is_refused(self):
        (Path(self.release()["metadata"]) / "ja/privacy_url.txt").write_text("https://shelf.invalid/other\n")
        page = self.solo(self.release()["id"])
        pointed = [item for item in page["questions"] if item["points"]]
        if not pointed:
            self.skipTest("no question with points is open")
        answer = {"value": "ok", "stamp": pointed[0]["stamp"], "points": [], "note": ""}
        with self.assertRaisesRegex(ValueError, "全部見てから"):
            self.solo(page["release"], answers_json=json.dumps({pointed[0]["id"]: answer}))

    def test_a_question_that_is_not_shown_is_refused(self):
        with self.assertRaisesRegex(ValueError, "画面にない質問"):
            self.solo(self.release()["id"], answers_json=json.dumps({"signing": {"value": "ok", "stamp": "x"}}))


class BeginTests(World):
    def test_a_failed_start_leaves_nothing_behind(self):
        before = (self.app / "Shelf.xcodeproj/project.pbxproj").read_text()
        with patch("launchtower.adopt_update", side_effect=ValueError("止まった")), self.assertRaisesRegex(ValueError, "止まった"):
            self.begin()
        self.assertEqual(before, (self.app / "Shelf.xcodeproj/project.pbxproj").read_text())
        self.assertFalse((self.folder / f"updates/{APP}/1.1.2-114").exists())
        with self.assertRaisesRegex(ValueError, "大きい番号"):
            self.begin(version="1.0.0")
        self.assertEqual(before, (self.app / "Shelf.xcodeproj/project.pbxproj").read_text())

    def test_a_finding_is_judged_by_the_person(self):
        (self.app / "App/Shelf.swift").write_text("import SwiftUI\nstruct Shelf: View { var body: some View { Text(\"本棚\") } }\n")
        page = self.reply(self.begin())
        finding = next(item for item in page["questions"] if item["id"].startswith("finding:"))
        answer = {"value": "accepted_risk", "stamp": finding["stamp"], "points": [], "note": ""}
        with self.assertRaisesRegex(ValueError, "理由を書いて"):
            self.solo(page["release"], answers_json=json.dumps({finding["id"]: answer}))
        answer["note"] = "ポリシーへのリンクは次の版で設定画面に足す。"
        page = self.solo(page["release"], answers_json=json.dumps({finding["id"]: answer}, ensure_ascii=False))
        self.assertEqual("blocked", self.checks()["source"]["state"])
        self.assertRegex(finding["ask"], r"[ぁ-ん].*どうしますか。$")
        self.assertTrue(any("当てはまらないのは" in line for line in finding["evidence"]))
        calls = self.owner.call_count if hasattr(self.owner, "call_count") else None
        self.go_on(page)
        check = self.checks()["source"]
        self.assertTrue([item for item in check["findings"] if item.get("accepted_risk")], check["message"][:300])
        if calls is not None:
            self.assertGreater(self.owner.call_count, calls)

    def test_a_version_finished_on_the_store_s_own_screens_is_confirmed_and_the_next_one_begins(self):
        release = self.begin()["release"]
        row = self.store.versions[self.store.add_version(NEW[0], "MANUAL")]
        row.update(state="READY_FOR_DISTRIBUTION", build=self.store.add_build(*NEW))
        execute(self.folder, self.db, argparse.Namespace(
            command="resume", id=release, phase="production", prepare=False, run=False, store=True, build_missing=False, apply_drafts=False,
            upload_build=False, submit=False, device=None, device_id=None))
        page = self.solo()
        self.assertEqual(([], True), (page["questions"], page["can_run"]))
        self.assertIn("もう公開されています", page["headline"])
        # The storefront still shows the version before it: nothing is recorded as published.
        page = self.go_on(page)
        self.assertEqual(["publication"], [item["code"] for item in page["problems"]])
        self.assertEqual(release, page["release"])
        self.store.published_as = {"version": NEW[0], "build": NEW[1]}
        page = self.go_on(page)
        self.assertEqual(("begin", NEW[0]), (page["phase"], page["version"]))

    def test_the_commit_is_offered_when_no_file_holds_the_numbers(self):
        artifact = self.root / "Shelf.ipa"
        artifact.write_text("x")
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.app, capture_output=True, text=True).stdout.strip()
        offered = solo.published_commits(str(self.app), "9.9", "9", str(artifact))
        self.assertEqual([commit], [item["value"] for item in offered])
        self.assertIn("作った時の最新", offered[0]["label"])

    def test_answers_of_an_older_version_are_offered_and_code_lists_are_boxes(self):
        older = {**self.parent, "id": f"{APP}/ios/1.0.0/90/production", "version": "1.0.0", "build": "90"}
        save_config(self.db, "releases", older)
        bare = {key: value for key, value in self.parent.items() if key != "intake"}
        save_config(self.db, "releases", bare)
        held = solo.earlier_answers(self.db, bare, self.profile["targets"]["ios"])
        self.assertEqual(DECLARATIONS["encryption"], held["encryption"])
        self.assertEqual("free", held["price"])
        self.profile["targets"]["ios"].pop("declarations")
        save_config(self.db, "profiles", self.profile)
        page = self.begin()
        self.assertIn("追加の申告が必要な分野・機能: どれもない", next(item for item in page["questions"] if item["id"] == "intake-same")["evidence"])
        page = self.reply(page, {"intake-same": "change"})
        boxes = next(item for item in page["questions"] if item["id"] == "intake:regulated")
        self.assertEqual("many", boxes["kind"])
        with self.assertRaisesRegex(ValueError, "選び直して"):
            self.solo(page["release"], answers_json=json.dumps({boxes["id"]: {"value": "none,health", "stamp": boxes["stamp"], "points": [], "note": ""}}))


class CatalogTests(unittest.TestCase):
    """What can be checked without running anything."""
    def test_every_stop_has_a_step_that_a_person_can_do_alone(self):
        code = (ROOT / "delivery/workflow.py").read_text() + (ROOT / "delivery/launchtower.py").read_text()
        steps = set(re.findall(r'\bstep\("([a-z_]+)"', code)) | set(CHECK_LABELS)
        play = {name for name in steps if name.startswith("play_")} | {"managed_publishing", "production_access", "local_draft"}
        self.assertEqual(set(), steps - play - solo.ROUTE.keys())
        for name, text in solo.ROUTE.items():
            self.assertNotRegex(text, r"AI|エージェント|Claude|Codex", name)
            self.assertRegex(text, r"(ます|ません)。", name)

    def test_countries_are_compared_with_the_ones_the_store_sells_in(self):
        said = {"remote": {"build": "1", "build_state": "VALID", "release_type": "MANUAL"}, "extra_locales": [], "missing_locales": [], "unlike": [],
                "unanswered": [], "rights": None, "placed": {}, "wanted": {}, "prices": {"prices": []}}
        base = {"id": "a/ios/1/1/production", "app": "a", "platform": "ios", "track": "production", "version": "1", "build": "1",
                "publication": "manual", "price": "free"}
        lands = lambda release, here, rest: [line for line in solo.differences({**base, **release}, {"platform": "ios", "locales": ["ja"], "bundle": "a.b"}, {  # noqa: E731
            **said, "territories": here, "not_sold": rest}, {}) if "配信" in line]
        # Kosovo is XKS in App Store Connect. A country Apple does not sell in is nobody's omission.
        self.assertEqual([], lands({"regions": ["JP", "XK"]}, ["JPN", "XKS"], ["USA"]))
        self.assertEqual([], lands({"region_scope": intake.WORLDWIDE}, ["JPN", "USA"], []))
        self.assertIn("US", lands({"region_scope": intake.WORLDWIDE}, ["JPN"], ["USA"])[0])
        self.assertEqual([], lands({"region_scope": intake.WORLDWIDE, "region_excludes": ["US"]}, ["JPN"], ["USA"]))

    def test_every_question_about_the_app_is_said_in_plain_words(self):
        said = solo.catalog()["about_app"]
        for item in intake.checklist({"id": "a", "app": "a", "platform": "ios", "track": "production", "version": "1", "build": "1"},
                                     {"platform": "ios", "locales": ["ja"], "bundle": "a.b"})["fields"]:
            self.assertRegex(said[item["key"]]["ask"], r"か。$", item["key"])
            row = solo.about_app(item, "s", "")
            self.assertNotIn("カンマ", row["how"])
            self.assertEqual(item["key"] in intake.CODE_LISTS, row["kind"] == "many", item["key"])

    def test_every_finding_that_can_stop_an_ios_app_says_how_to_settle_it(self):
        guard = (ROOT / "agent-os/hooks/launchtower-guard.sh").read_text(encoding="utf-8")
        stops = set(re.findall(r'\b(?:critical|high)\s+"((?:APPLE|BOTH|FLUTTER|RN|IONIC)-[A-Z0-9.-]+)"', guard))
        stops |= set(re.findall(r'"(?:critical|high)",\s*"(APPLE-[A-Z0-9-]+)"', (ROOT / "scripts/validate-privacy-manifest.py").read_text(encoding="utf-8")))
        said = solo.catalog()["findings"]
        self.assertGreater(len(stops), 40)
        self.assertEqual(set(), stops - said.keys())
        for name, words in said.items():
            self.assertIn(name, audit_text.NAMES)
            self.assertRegex(words["fix"], r"。$", name)
            self.assertRegex(words["not_applicable"], r"[。）]$", name)

    def test_every_box_of_the_checklist_is_settled_by_something(self):
        book = solo.catalog()
        asked = [box for question in book["questions"] for box in question.get("boxes", [])]
        covered = set(asked) | set(book["derived"]) | set(book["fixed_na"]) | set(book["advice"])
        self.assertEqual(set(book["box_digests"]), covered)

    def test_a_changed_box_is_read_again(self):
        """Read the box, correct the question that stands for it in data/solo-questions.json, then its digest."""
        text = (ROOT / "docs/PRE-SUBMISSION-CHECKLIST.md").read_text()
        boxes = {name: hashlib.sha256(line.strip().encode()).hexdigest()[:12] for name, line in re.findall(r"^- \[ \] \*\*([A-Z]+-\d+)\*\* (.*)$", text, re.M)}
        self.assertEqual(boxes, solo.catalog()["box_digests"])

    def test_every_answer_can_be_recorded(self):
        for question in solo.catalog()["questions"]:
            for option in solo.options(question, dict.fromkeys(solo.catalog()["facts"])):
                text = solo.sentence(question, {"note": ""}, option["label"])
                with self.subTest(question["id"], option=option["value"]):
                    updating.proof(argparse.Namespace(checked_by="person", evidence="Launch Towerの質問への答え", values_json=None), "ok", text, now())
                    updating.checked_note(text)
            self.assertIn(question["stage"], ("before", "device", "draft"))
            self.assertNotRegex(question["ask"] + question["how"] + question["fix"], r"エージェント|Claude|AIに(?:頼|聞)")


if __name__ == "__main__":
    unittest.main()
