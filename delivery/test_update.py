import argparse
import json
import subprocess
import tempfile
import unittest
from test_owner_auth import simulated_owner
from pathlib import Path
from unittest.mock import patch

import launchtower
import solo
import update as updating
from launchtower import database, execute, fetch

PLIST = "<plist><dict>{}</dict></plist>"
HEALTH = "<key>NSHealthShareUsageDescription</key><string>a</string>"
WRITE = "<key>NSHealthUpdateUsageDescription</key><string>b</string>"


class UpdateTests(unittest.TestCase):
    def setUp(self):
        simulated_owner(self)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.folder, self.repo, self.metadata = root / "workspace", root / "app", root / "metadata"
        (self.repo / "ios").mkdir(parents=True)
        self.metadata.mkdir()
        (self.metadata / "subtitle.txt").write_text("新しいサブタイトル\n")
        (self.metadata / "description.txt").write_text("一行目\n二行目\n")
        self.write("ios/Info.plist", PLIST.format(HEALTH + WRITE))
        self.write("db.dart", "int get schemaVersion => 8;\n")
        self.git("init", "-q")
        self.commit("published")
        self.git("tag", "v1.0")
        for name, replacement in (("launchtower.device_inventory", None), ("launchtower.audit", None)):
            patcher = patch(name, return_value=replacement)
            self.audit = patcher.start()
            self.addCleanup(patcher.stop)

    def write(self, name, text):
        (self.repo / name).write_text(text)

    def git(self, *argv):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *argv], check=True, capture_output=True)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def run_command(self, command, **args):
        with database(self.folder) as db:
            return execute(self.folder, db, argparse.Namespace(command=command, **args))

    def adopt(self, **extra):
        values = {"app": None, "name": "Sample Bar", "repo": self.repo, "bundle": "dev.storegatetest.bar",
                  "method": "flutter", "platform": "ios", "version": "1.1.0", "build": "7", "published_version": "1.0",
                  "published_ref": "v1.0", "store_id": "1234567890", "metadata": self.metadata, "pack": None}
        return self.run_command("update", **{**values, **extra})["update"]

    def record(self, item, outcome="ok", note="適用条件と機能を照合した", values=None, source=None):
        return self.run_command("update-record", id="sample-bar/ios/1.1.0/7/production", item=item, outcome=outcome,
                                note=note, checked_by="person", evidence="テストの確認票", values_json=None if values is None else json.dumps(values), source=source)

    def rows(self, report):
        rows = [row for group in report["remaining"].values() for row in group] + report["done"]
        return {row["id"]: row for row in rows}

    def test_record_during_build_wait_keeps_independent_evidence(self):
        rid = self.adopt()["id"]
        def during_wait(*args, **kwargs):
            self.record("store.age_rating", "waiting_person", "対象年齢を本人に確認中")
            with self.assertRaisesRegex(ValueError, "ビルドが実行中"):
                self.record("device.overwrite_update")
        with patch("launchtower.wait_for_host", side_effect=during_wait), patch("launchtower.build"):
            self.run_command("build", id=rid, wait=1)
        self.assertEqual(self.rows(self.run_command("update-status", id=rid)["update"])["store.age_rating"]["state"],
                         "waiting_person")

    def test_one_final_diff_per_update(self):
        with patch.object(updating, "source_diff", wraps=updating.source_diff) as diff:
            self.adopt()
            self.assertEqual(diff.call_count, 1)

    def test_release_paths_survive_sparse_edits_and_null_clears(self):
        rid = self.adopt()["id"]
        file = self.folder / "release.json"
        def register(**fields):
            file.write_text(json.dumps(dict(app="sample-bar", platform="ios", version="1.1.0", build="7", **fields)))
            return self.run_command("release", file=file)
        register(artifact="old.ipa", pack="art")
        changes = register(publication="manual")["paths"]
        self.assertEqual(set(changes["kept"]), {"pack", "artifact", "metadata", "artifact_pattern"})
        self.assertEqual(["artifact"], register(artifact=None)["paths"]["cleared"])
        with database(self.folder) as db:
            release = fetch(db, "releases", rid)
        self.assertIsNone(release["artifact"])
        self.assertEqual(str(self.metadata), release["metadata"])
        self.assertEqual(str(self.folder / "art"), release["pack"])

    def test_custom_flutter_output_is_open_before_build(self):
        self.adopt()
        with database(self.folder) as db:
            profile = fetch(db, "profiles", "sample-bar")
            profile["targets"]["ios"]["build_command"] = ["bash", "make-ipa.sh"]
            launchtower.save_config(db, "profiles", profile)
        result = self.adopt(build="8")
        with database(self.folder) as db:
            self.assertFalse(fetch(db, "releases", result["id"]).get("artifact_pattern"))
        self.assertIn("受け取り先", str(result["notes"]))

    def test_a_published_app_is_adopted_audited_and_gated(self):
        report = self.adopt()
        self.assertTrue(self.audit.called)
        self.assertFalse(report["ready"])
        self.assertEqual("ok", self.rows(report)["source.permission_diff"]["state"])
        self.assertTrue(any("年齢制限" in text for text in report["person_requests"]))
        self.assertTrue(any(text.startswith("開始時の確認") for text in report["person_requests"]))
        with database(self.folder) as db:
            release = fetch(db, "releases", report["id"])
        self.assertIs(False, release["first"])
        status = self.run_command("status", id=report["id"])
        check = next(item for item in status["checks"] if item["name"] == "update_readiness")
        self.assertEqual("pending", check["state"])

    def test_a_lost_purpose_string_and_a_schema_change_are_reported(self):
        self.write("ios/Info.plist", PLIST.format(HEALTH))
        self.write("db.dart", "int get schemaVersion => 12;\n")
        report = self.adopt()
        rows = self.rows(report)
        self.assertEqual("needs_change", rows["source.permission_diff"]["state"])
        self.assertIn("NSHealthUpdateUsageDescription", rows["source.permission_diff"]["note"])
        self.assertIn("schemaVersion 12", rows["source.data_migration"]["note"])
        self.assertEqual("open", rows["source.data_migration"]["state"])

    def test_the_required_iphone_size_is_judged_from_the_pixel_size(self):
        report = self.adopt()

        def state(*images):
            with database(self.folder) as db:
                release = fetch(db, "releases", report["id"])
                profile = json.loads(db.execute("SELECT data FROM profiles").fetchone()["data"])
                rows, _ = updating.evaluate(db, self.repo, profile["targets"]["ios"], release, {}, images)
            return next(row for row in rows if row["id"] == "store.screenshot_sizes")

        def shot(width, height, slot="iphone"):
            return {"locale": "ja", "slot": slot, "order": 1, "width": width, "height": height}

        # As before: no pack leaves the item open, and a pack with only the large iPhone size needs a change.
        self.assertEqual("open", state()["state"])
        large = state(shot(1290, 2796))
        self.assertEqual("needs_change", large["state"])
        self.assertIn("medium", large["note"])
        self.assertEqual("open", state(shot(1290, 2796), shot(1179, 2556, "iphone-medium"))["state"])
        # The size decides, not the folder: a medium image in the large folder counts, a large one named medium does not.
        self.assertEqual("open", state(shot(1179, 2556))["state"])
        self.assertEqual("needs_change", state(shot(1290, 2796, "iphone-medium"))["state"])

    def test_the_required_mac_size_is_judged_from_the_pixel_size(self):
        report = self.adopt(platform="macos")
        self.assertEqual("sample-bar/macos/1.1.0/7/production", report["id"])

        def state(*images):
            with database(self.folder) as db:
                release = fetch(db, "releases", report["id"])
                profile = json.loads(db.execute("SELECT data FROM profiles").fetchone()["data"])
                rows, _ = updating.evaluate(db, self.repo, profile["targets"]["macos"], release, {}, images)
            return next(row for row in rows if row["id"] == "store.screenshot_sizes")

        def shot(width, height):
            return {"locale": "ja", "slot": "mac", "order": 1, "width": width, "height": height}

        self.assertEqual("open", state()["state"])
        self.assertEqual("open", state(shot(2560, 1600))["state"])
        wrong = state(shot(1600, 1000))
        self.assertEqual("needs_change", wrong["state"])
        self.assertIn("Macの必須サイズ", wrong["note"])
        # The iPhone requirement is not applied to a Mac release.
        self.assertEqual("open", state(shot(2560, 1600), {**shot(1290, 2796), "order": 2})["state"])

    def test_without_the_published_ref_the_diff_stays_open(self):
        report = self.adopt(published_ref=None)
        self.assertEqual("open", self.rows(report)["source.permission_diff"]["state"])

    def test_android_permissions_ignore_removals_and_debug_manifests(self):
        found = updating.facts({"app/src/main/AndroidManifest.xml":
                                '<uses-permission android:name="a.CAMERA"/>'
                                '<uses-permission android:name="a.GONE" tools:node="remove"/>'})
        self.assertEqual({"a.CAMERA"}, found["android_permissions"])
        self.assertIsNone(updating.relevant("app/src/debug/AndroidManifest.xml"))

    def test_public_pages_require_registered_urls_and_content(self):
        rid = self.adopt()["id"]
        url = "https://example.com/support"
        privacy = "https://example.com/privacy"
        (self.metadata / "support_url.txt").write_text(url)
        (self.metadata / "privacy_url.txt").write_text(privacy)
        args = dict(id=rid, item="store.public_pages", outcome="ok", note="日付と記載内容を読み照合", values_json=None,
                    checked_by="ai", evidence="公開ページ本文", source=url, page=[privacy],
                    point=["date", "communication", "contact", "privacy"])
        for changes in (dict(point=[]), dict(note="HTTP 200"), dict(source="https://example.com/other"),
                        dict(source=url+"?x"), dict(source="https://user@example.com/support"), dict(page=[])):
            with self.assertRaises(ValueError):
                self.run_command("update-record", **{**args, **changes})
        row = self.rows(self.run_command("update-record", **args)["update"])["store.public_pages"]
        self.assertEqual(row["checked_by"], "ai")
        self.assertIn(url, row["pages"])
        self.assertTrue(row["checked_at"])
        (self.metadata / "support_url.txt").write_text(url + "2")
        self.assertEqual(self.rows(self.run_command("update-status", id=rid)["update"])["store.public_pages"]["state"], "stale")

    def test_legacy_update_record_is_retained_without_inventing_a_checker(self):
        rid = self.adopt()["id"]
        with database(self.folder) as db:
            release = fetch(db, "releases", rid)
            target = fetch(db, "profiles", release["app"])["targets"]["ios"]
            item = next(i for i in updating.checks_for("ios") if i["id"] == "store.age_rating")
            key = updating.basis_digest(release, target, item, {})
            launchtower.record(db, release, "update:store.age_rating", key, "ok", {"message": "旧記録"})
            state, note, proof = updating.saved(db, release, item, key)
            self.assertEqual((state, proof["checked_by"]), ("stale", "unknown"))
            self.assertIn("記録者不明", note)
            self.assertEqual(launchtower.observe(db, release, "update:store.age_rating", key, "")["message"], "旧記録")

    def test_screenshots_do_not_depend_on_the_text(self):
        rid = self.adopt()["id"]
        self.run_command("update-record", id=rid, item="store.screenshots", outcome="ok", checked_by="person",
                         source="https://appstoreconnect.apple.com/apps/1234567890/distribution",
                         values_json=None, note="表示順と枚数を照合", evidence="メディアマネージャー")
        (self.metadata / "keywords.txt").write_text("new")
        self.assertEqual(self.rows(self.run_command("update-status", id=rid)["update"])["store.screenshots"]["state"], "ok")

    def test_listing_is_compared_without_keeping_the_screen_text(self):
        self.adopt()
        old = self.record("store.listing_text", outcome=None, note=None,
                          values={"ja": {"subtitle": "AIの古い説明", "description": "一行目\n二行目"}})
        self.assertEqual("needs_change", old["recorded"]["state"])
        self.assertNotIn("AIの古い説明", old["recorded"]["note"])
        new = self.record("store.listing_text", outcome=None, note=None,
                          values={"ja": {"subtitle": "新しいサブタイトル", "description": "一行目\r\n二行目\r\n"}})
        self.assertEqual("ok", new["recorded"]["state"])
        with self.assertRaises(ValueError):
            self.record("store.listing_text", note="見た")

    def test_all_items_resolved_passes_and_a_source_change_reopens_source_items(self):
        report = self.adopt(published_ref=None)
        with patch("launchtower.artifact_status", return_value={"name": "artifact", "state": "pass", "sha256": "a" * 64,
                                                            "message": "ok", "sdk": None}):
            for identifier in self.rows(report):
                if identifier == "store.listing_text":
                    self.record(identifier, outcome=None, note=None,
                                values={"ja": {"subtitle": "新しいサブタイトル", "description": "一行目\n二行目"}})
                else:
                    self.record(identifier, outcome="not_applicable")
            done = self.run_command("update-status", id=report["id"])["update"]
            self.assertTrue(done["ready"], done["remaining"])
            self.write("db.dart", "int get schemaVersion => 9;\n")
            changed = self.run_command("update-status", id=report["id"])["update"]
        self.assertEqual("stale", self.rows(changed)["source.data_migration"]["state"])
        self.assertEqual("not_applicable", self.rows(changed)["store.age_rating"]["state"])

    def test_notes_with_contacts_and_unsigned_device_results_are_refused(self):
        self.adopt()
        for item, note in (("store.review_info", "someone@example.org に変更"), ("store.review_info", "someone＠example.org"),
                           ("store.review_info", "someone (at) example (dot) org"), ("store.review_info", "HTTPS://example.org"),
                           ("store.review_info", "電話 03-1234-5678"), ("store.review_info", "pw=abc"),
                           ("device.overwrite_update", "引き継げた")):
            with self.assertRaises(ValueError):
                self.record(item, note=note)
        with self.assertRaises(ValueError):
            self.record("store.unknown")

    # P3-F / F10-12: the App Store asks for a higher version than the one on sale; Google Play orders by the build.
    def test_an_older_version_is_refused_for_the_app_store_and_only_noted_for_google_play(self):
        with self.assertRaises(ValueError) as refused:
            self.adopt(version="0.9", published_version="1.0")
        self.assertIn("公開中の版より新しい版", str(refused.exception))
        self.assertEqual("sample-bar/ios/1.10/7/production", self.adopt(version="1.10", published_version="1.9")["id"])
        self.assertNotIn("notes", self.adopt(version="1.10", published_version="1.9"))
        self.assertEqual("sample-bar/ios/2.0-beta/7/production", self.adopt(version="2.0-beta", published_version="3.0")["id"])
        (self.repo / "android").mkdir()
        play = self.adopt(name="Play Bar", platform="android", version="1.0", published_version="2026.1", store_id=None,
                          bundle="dev.storegatetest.play", metadata=None)
        self.assertEqual("play-bar/android/1.0/7/production", play["id"])
        self.assertTrue(any("2026.1 より小さい番号" in text for text in play["notes"]))

    # F10-12: --reuse alone copied nothing and said nothing; a name that is not used is said.
    def test_reuse_without_the_version_to_copy_from_is_refused_and_an_unused_name_is_said(self):
        self.adopt()
        with self.assertRaises(ValueError) as refused:
            self.adopt(app="sample-bar", reuse=["regions"], version="1.2.0", build="8", published_version="1.1.0", metadata=None)
        self.assertIn("--from-release", str(refused.exception))
        again = self.adopt(app="sample-bar", name="Another Name")
        self.assertTrue(any("「Sample Bar」" in text and "--name" in text for text in again["notes"]))

    # P3-G / F10-04: a listing folder that is not there is refused at `update`, and named when it goes missing later.
    def test_a_listing_folder_that_is_not_there_is_named(self):
        with self.assertRaises(ValueError) as refused:
            self.adopt(metadata=self.repo.parent / "no-such-listing")
        self.assertIn("掲載原稿のフォルダが見つかりません", str(refused.exception))
        self.assertIn("no-such-listing", str(refused.exception))
        with database(self.folder) as db:
            self.assertEqual([], list(db.execute("SELECT id FROM profiles")))
        report = self.adopt()
        gone = self.metadata.rename(self.metadata.with_name("metadata-moved"))
        with self.assertRaises(ValueError) as refused:
            self.record("store.listing_text", outcome=None, note=None, values={"ja": {"subtitle": "x", "description": "y"}})
        self.assertIn(f"掲載原稿のフォルダが見つかりません: {self.metadata}", str(refused.exception))
        resumed = self.run_command("resume", id=report["id"], phase=None, prepare=False, run=False, store=False,
                                   device=None, device_id=None)["resume"]
        step = next(item for item in resumed["steps"] if item["code"] == "metadata")
        self.assertIn(str(self.metadata), step["reason"])
        self.assertIn("元の場所へ戻す", step["resume_when"])
        gone.rename(self.metadata)

    # P3-A / P3-B / F10-09: an archived version is listed apart, named with the way back, and never updated out of sight.
    def test_an_archived_version_is_listed_apart_and_update_and_resume_say_how_to_bring_it_back(self):
        report = self.adopt()
        self.assertNotIn("archived", self.run_command("list"))
        put_away = self.run_command("archive", id=report["id"], app=False, restore=False, delete=False, confirm_delete=None)
        self.assertIn(f"archive {report['id']} --restore", put_away["archive"]["note"])
        listed = self.run_command("list")
        self.assertEqual(([], [report["id"]]), (listed["releases"], listed["archived"]))
        self.assertIn("--restore", listed["archived_note"])
        with self.assertRaises(ValueError) as refused:
            self.adopt(app="sample-bar")
        self.assertIn(f"archive {report['id']} --restore", str(refused.exception))
        with self.assertRaises(ValueError) as refused:
            self.run_command("resume", id="sample-bar", phase=None, prepare=False, run=False, store=False,
                             device=None, device_id=None)
        self.assertIn("すべてアーカイブ済み", str(refused.exception))
        self.assertIn("archive sample-bar --app --restore", str(refused.exception))
        with self.assertRaises(ValueError) as refused:
            self.run_command("status", id="sample-bar")
        self.assertIn(report["id"] + "（アーカイブ済み）", str(refused.exception))

    # F10-02: an ID that is not an app's says which one to give, and leaves no lock file behind.
    def test_a_version_id_given_as_an_app_id_names_the_app_and_makes_no_lock_file(self):
        report = self.adopt()
        before = sorted(path.name for path in self.folder.rglob("*.lock"))
        for command, fields in (("play-account", {"set": None}), ("store-ids", {"values_json": None}),
                                ("move-app", {"repo": self.repo})):
            with self.assertRaises(ValueError) as refused:
                self.run_command(command, app=report["id"], **fields)
            self.assertTrue(str(refused.exception).startswith("登録を確認してください。"), command)
            self.assertIn("これは版のIDです。アプリIDを指定してください: sample-bar", str(refused.exception), command)
        with self.assertRaises(ValueError) as refused:
            self.run_command("play-account", app="../../outside", set=None)
        self.assertIn("`list`", str(refused.exception))
        self.assertEqual(before, sorted(path.name for path in self.folder.rglob("*.lock")))
        self.assertFalse((self.folder.parent / "outside.lock").exists())

    # P3-E: a moved app folder is named with what to do, and `move-app` changes only the places.
    def test_a_moved_app_folder_is_named_and_move_app_points_the_app_at_the_new_place(self):
        inside = self.repo / "listing"
        inside.mkdir()
        (inside / "description.txt").write_text("一行目\n")
        self.commit("listing")
        report = self.adopt(metadata=inside)
        self.run_command("store-ids", app="sample-bar", values_json=json.dumps({"ios": {"team_id": "ABCDE12345"}}))
        with self.assertRaises(ValueError) as refused:
            self.run_command("move-app", app="sample-bar", repo=self.repo.parent / "elsewhere")
        self.assertIn("フォルダが見つかりません", str(refused.exception))
        other = self.repo.parent / "other"
        other.mkdir()
        with self.assertRaises(ValueError):
            self.run_command("move-app", app="sample-bar", repo=other)  # not a Git folder: nothing could be audited
        # R5-03: while the old folder is there the place is not saved at once: it is said, with a confirmation value.
        with tempfile.TemporaryDirectory(dir=self.repo.parent) as copied:
            copy = Path(copied).resolve() / "copy"
            subprocess.run(["git", "clone", "-q", str(self.repo), str(copy)], check=True, capture_output=True)
            shown = self.run_command("move-app", app="sample-bar", repo=copy)["moved"]
            self.assertEqual(("confirm_required", str(self.repo), str(copy)), (shown["state"], shown["from"], shown["repo"]))
            self.assertTrue(any("元のフォルダがまだあります" in line for line in shown["warnings"]), shown["warnings"])
            with database(self.folder) as db:
                self.assertEqual(str(self.repo), fetch(db, "profiles", "sample-bar")["repo"])
        new = self.repo.rename(self.repo.parent / "app renamed")
        row = next(item for item in self.run_command("list")["releases"] if item["id"] == report["id"])
        self.assertIn(f"アプリのフォルダが見つかりません: {self.repo}", row["next"])
        self.assertNotIn("Errno", row["next"])
        resumed = self.run_command("resume", id=report["id"], phase=None, prepare=False, run=False, store=False,
                                   device=None, device_id=None)["resume"]
        source = next(item for item in resumed["steps"] if item["code"] == "source")
        self.assertEqual("no_folder", source["cause"])
        self.assertIn("move-app", source["resume_when"])
        with self.assertRaises(ValueError) as refused:
            self.adopt(app="sample-bar", version="1.2.0", build="8", published_version="1.1.0", metadata=None)
        self.assertIn("アプリのフォルダが見つかりません", str(refused.exception))
        # R5-03: nothing in a folder says which app it is, so the first run only shows what would change.
        shown = self.run_command("move-app", app="sample-bar", repo=new)["moved"]
        self.assertEqual(("confirm_required", [], [report["id"]]), (shown["state"], shown["warnings"], shown["releases"]))
        self.assertIn("まだ保存していません", shown["next"])
        with database(self.folder) as db:
            self.assertEqual(str(self.repo), fetch(db, "profiles", "sample-bar")["repo"])
        # A value that is not the one shown saves nothing and says so.
        wrong = self.run_command("move-app", app="sample-bar", repo=new, confirm="0" * 64)["moved"]
        self.assertEqual("confirm_required", wrong["state"])
        self.assertIn("合いません", wrong["next"])
        # Another app's Git folder, and a folder inside the right one, are told apart by what is missing or around them.
        stranger = self.repo.parent / "another app"
        stranger.mkdir()
        (stranger / "main.dart").write_text("another\n")
        for argv in (["init", "-q"], ["add", "-A"],
                     ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "commit", "-qm", "c"]):
            subprocess.run(["git", "-C", str(stranger), *argv], check=True, capture_output=True)
        mistaken = self.run_command("move-app", app="sample-bar", repo=stranger)["moved"]
        self.assertTrue(any("新しいフォルダに無いもの" in line and str(stranger / "listing") in line
                            for line in mistaken["warnings"]), mistaken["warnings"])
        inner = self.run_command("move-app", app="sample-bar", repo=new / "listing")["moved"]
        self.assertTrue(any("別のGitフォルダ" in line for line in inner["warnings"]), inner["warnings"])
        # A place saved by mistake is put right with the same command, although the mistaken folder is still there.
        self.assertEqual("moved", self.run_command("move-app", app="sample-bar", repo=stranger,
                                                   confirm=mistaken["confirmation"])["moved"]["state"])
        again = self.run_command("move-app", app="sample-bar", repo=new)["moved"]
        self.assertEqual(("confirm_required", str(stranger)), (again["state"], again["from"]))
        self.assertTrue(any("元のフォルダがまだあります" in line for line in again["warnings"]), again["warnings"])
        self.assertNotEqual(shown["confirmation"], again["confirmation"])
        moved = self.run_command("move-app", app="sample-bar", repo=new, confirm=again["confirmation"])["moved"]
        self.assertEqual(("moved", str(stranger), str(new), [report["id"]]),
                         (moved["state"], moved["from"], moved["repo"], moved["releases_updated"]))
        with database(self.folder) as db:
            profile, release = fetch(db, "profiles", "sample-bar"), fetch(db, "releases", report["id"])
        self.assertEqual((str(new), "ABCDE12345"), (profile["repo"], profile["targets"]["ios"]["team_id"]))
        self.assertEqual(str(new / "listing"), release["metadata"])
        row = next(item for item in self.run_command("list")["releases"] if item["id"] == report["id"])
        self.assertNotIn("アプリのフォルダが見つかりません", row.get("next") or "")
        new.rename(self.repo)

    # F10-05: a device or an operation is named, never a person.
    def test_an_address_in_a_device_name_or_an_operation_is_refused_without_repeating_it(self):
        report = self.adopt()
        for surface, extra in (("device_store", {}), ("running_app", {})):
            with self.assertRaises(ValueError) as refused:
                self.run_command("record-readback", id=report["id"], surface=surface, device="tester@example.com の iPhone",
                                 note="設定で見た", version="1.1.0", build="7", source=None, state=None)
            self.assertIn("端末名", str(refused.exception))
            self.assertNotIn("example.com", str(refused.exception))
        with database(self.folder) as db:
            profile = fetch(db, "profiles", "sample-bar")
            for plan in ({"tester@example.com": ["起動"]}, {"iPhone 15": ["tester@example.com に送る"]}):
                with self.assertRaises(ValueError) as refused:
                    launchtower.release_from(self.folder / "x.json", profile, {
                        "app": "sample-bar", "platform": "ios", "version": "1.3.0", "build": "9", "test_plan": plan})
                self.assertNotIn("example.com", str(refused.exception))

    # P3-D: what was typed is checked before anything is recorded, so a refused Play reading leaves the steps as they were.
    # Compare ledger effects under the same host conditions. A concurrent build can stop between these reads.
    @patch("preflight.running_build_problem", new=lambda: None)
    @patch("preflight.memory_problem", new=lambda: None)
    def test_a_play_reading_refused_for_what_was_typed_leaves_no_failed_reading(self):
        (self.repo / "android").mkdir()
        play = self.adopt(name="Play Bar", platform="android", version="1.0", published_version="0.9", store_id=None,
                          bundle="dev.storegatetest.play", metadata=None)
        resume = lambda: self.run_command("resume", id=play["id"], phase=None, prepare=False, run=False, store=False,
                                          device=None, device_id=None)["resume"]
        before = resume()
        with self.assertRaises(ValueError) as refused:
            self.run_command("record-readback", id=play["id"], surface="production_store", device=None, note=None,
                             version="1.0", build="7", state="draft",
                             source="https://play.google.com/console/u/0/developers/1/app/2/app-dashboard")
        self.assertIn("store-ids", str(refused.exception))
        after = resume()
        self.assertEqual([item["code"] for item in before["steps"]], [item["code"] for item in after["steps"]])
        self.assertEqual(before["state"], after["state"])

    # F10-03: a settings file that leaves out a required item names it.
    def test_a_settings_file_names_the_required_item_it_leaves_out(self):
        self.adopt()
        source = self.folder / "hand.json"
        for value, words in (({"id": "x", "name": "X", "targets": {}}, "repo"), ([1], "オブジェクト"),
                             ({"id": "x", "name": "X", "repo": str(self.repo), "targets": {"ios": {"bundle": "dev.example.x"}}},
                              "build_method")):
            source.write_text(json.dumps(value))
            with self.assertRaises(ValueError) as refused:
                self.run_command("register", file=source)
            self.assertIn(words, str(refused.exception))
        for value, words in (({"app": "sample-bar", "version": "1.4.0", "build": "9"}, "platform"),
                             ({"platform": "ios"}, "app"),
                             ({"app": "sample-bar", "platform": "android", "version": "1.4.0", "build": "9"}, "対象にありません"),
                             ({"app": "sample-bar", "platform": "ios", "version": "1.4.0", "build": "9", "metadata": 3}, "metadata")):
            source.write_text(json.dumps(value))
            with self.assertRaises(ValueError) as refused:
                self.run_command("release", file=source)
            self.assertIn(words, str(refused.exception))
        with self.assertRaises(ValueError) as refused:
            self.run_command("register", file=self.folder)
        self.assertIn("フォルダではなく", str(refused.exception))

    # F10-11: JSON that cannot be read is said in words, not as a parser error.
    def test_store_conditions_that_are_not_json_are_refused_in_words(self):
        report = self.adopt()
        with self.assertRaises(ValueError) as refused:
            self.run_command("record-store-conditions", id=report["id"], values_json="{not json",
                             source="https://appstoreconnect.apple.com/apps/1234567890/distribution")
        self.assertEqual("値をJSONオブジェクトで指定してください。", str(refused.exception))

    def test_review_history_is_scoped_to_the_previous_store_and_version(self):
        from ledger import save_operation
        before = self.adopt()
        self.assertIn("未確認", before["previous_review"]["message"])
        with database(self.folder) as db:
            release = fetch(db, "releases", before["id"])
            save_operation(db, release, "rejection-note", "a", "recorded", {"guideline": "2.1", "note": "実機動画の依頼"})
            save_operation(db, release, "rejection-fix", "b", "used", {"fixed": "録画を添付"})
        after = self.adopt(app="sample-bar", published_version="1.1.0", version="1.2.0", build="8", metadata=None)
        self.assertIn("2.1", after["previous_review"]["message"])
        self.assertIn("実機動画の依頼", after["previous_review"]["message"])
        self.assertIn("録画を添付", after["previous_review"]["message"])
        self.assertIn("未確認", self.run_command("update-status", id=before["id"])["update"]["previous_review"]["message"])

    def test_apple_regions_come_from_the_console_not_the_plan(self):
        rid = self.adopt()["id"]
        with database(self.folder) as db:
            release = fetch(db, "releases", rid)
            release.update(regions=["JP", "FR"], publication="manual")
            launchtower.save_config(db, "releases", release)
        def packet():
            return str(self.run_command("approval-packet", id=rid, action="submit", baseline=False))
        def regions(values):
            self.run_command("record-store-conditions", id=rid, values_json=json.dumps({"regions": values}),
                             source="https://appstoreconnect.apple.com/apps/1234567890/distribution")
            return self.run_command("update-status", id=rid)["update"]["region_comparison"]
        self.assertIn("未照合", packet())
        comparison = regions(["US", "JP"])
        self.assertEqual(comparison["missing"], ["FR"])
        self.assertEqual(comparison["unexpected"], ["US"])
        self.assertIn("フランス配信なし", comparison["france"])
        self.assertIn("予定外 US", packet())
        self.assertIn("不足 FR", packet())
        self.assertIn("フランス配信あり", regions(["FR", "JP"])["france"])
        self.assertIn("未確認", regions("unknown")["france"])
        self.assertIn("未照合", packet())

    def test_screen_choice_once_no_retry_and_no_guessing_worldwide(self):
        from apple_screen import comparison
        from intake import WORLDWIDE
        from ledger import save_operation
        with patch("launchtower.auth_checks", return_value=[{"outcome": "missing"}]):
            report = self.adopt()
            self.assertIn("Transporter", report["apple_screen"]["advice"])
            self.assertNotIn("advice", self.adopt()["apple_screen"])
        rid = report["id"]
        with database(self.folder) as db:
            release = fetch(db, "releases", rid)
            save_operation(db, release, "upload-build", "q", "unknown", {})
        with patch("launchtower.artifact_status", return_value=dict(name="artifact", state="pass", sha256="c" * 64)):
            self.assertIn("再送せず", self.run_command("apple-screen", id=rid)["apple_screen"]["hold"])
        release.update(region_scope=WORLDWIDE, region_excludes=["FR"])
        saved = {"regions": {"value": ["JP"], "observed_at": "t"}}
        self.assertFalse(comparison(release, saved)["matches"])
        saved["available_regions"] = {"value": ["JP", "FR", "US"], "observed_at": "t"}
        self.assertEqual(comparison(release, saved)["missing"], ["US"])
        saved["regions"]["value"].append("US")
        self.assertTrue(comparison(release, saved)["matches"])
        self.assertIn("フランス配信あり", comparison(release, {"apple_territories": {"value": ["FRA"]}})["france"])

    def test_automatic_screen_publication_requires_both_authorizations(self):
        import apple_screen
        from types import SimpleNamespace
        rid = self.adopt()["id"]
        with database(self.folder) as db:
            release = fetch(db, "releases", rid)
            release["publication"] = "automatic"
            state = {"apple_screen": {"next": "approval", "hold": "", "automatic": True, "records": [],
                                      "scopes": {"upload": "u", "draft": "d", "build_selection": "d"}},
                     "region_comparison": {"matches": True}, "checks": []}
            def plan(**options):
                return launchtower.screen_plan(db, {}, release, state, {"metadata": "m"}, SimpleNamespace(**options))
            with patch("launchtower.review_sections", return_value=[]):
                preview = plan()
                args = dict(approve=preview["confirmation"], approve_publication=preview["publication_confirmation"])
                with patch("owner_auth.authorize", side_effect=[{"at": "first"}, ValueError("cancelled")]) as auth:
                    with self.assertRaisesRegex(ValueError, "cancelled"):
                        plan(**args)
                    self.assertEqual(["screen-submit", "screen-publish"], [c.args[0] for c in auth.call_args_list])
                    self.assertIsNone(apple_screen.active(db, release, "approval"))
                self.assertEqual("submission", plan(**args)["next"])
                row = apple_screen.active(db, release, "approval")
                self.assertTrue(apple_screen.approved(release, row))
                changed = json.loads(row["data"])
                changed["publication_proof"] = changed["owner_proof"]
                self.assertFalse(apple_screen.approved(release, {**row, "data": json.dumps(changed)}))

    def test_screen_path_joins_a_version_to_its_packet_and_never_sends(self):
        from ledger import save_config
        rid = self.adopt()["id"]
        url = "https://appstoreconnect.apple.com/apps/1234567890/distribution"
        with database(self.folder) as db:
            release = fetch(db, "releases", rid)
            release.update(regions=["JP"], publication="manual", price="free", purchases=False)
            save_config(db, "releases", release)
        def read(item, **changes):
            args = dict(id=rid, item=item, source=url, value="in_review" if item == "submission" else "complete",
                        version="1.1.0", build="7", note="画面を再読み込みして照合", checked_by="person")
            return self.run_command("record-store-state", **{**args, **changes})
        def plan(**args):
            return self.run_command("apple-screen", id=rid, **args)["apple_screen"]
        with patch("stores.Apple", side_effect=AssertionError("no network")):
            self.assertEqual(plan()["next"], "upload")
            with self.assertRaises(ValueError):
                read("upload")
            artifact = dict(name="artifact", state="pass", sha256="b" * 64, message="署名と版を照合", format=".ipa")
            with patch("launchtower.artifact_status", return_value=artifact):
                for item, changes in [("draft", {}), ("upload", dict(build="8")), ("upload", dict(version="2.0")),
                                      ("upload", dict(source=url.replace("1234567890", "123")))]:
                    with self.assertRaises(ValueError):
                        read(item, **changes)
                read("upload")
                read("draft")
                read("build_selection")
                with self.assertRaises(ValueError):
                    read("submission")
                self.assertNotIn("confirmation", plan())
                self.run_command("record-store-conditions", id=rid, source=url, values_json='{"regions":["JP"]}')
                self.assertNotIn("confirmation", plan())
                real_snapshot = launchtower.snapshot
                def completed_fixture(*args, **kwargs):
                    state, keys = real_snapshot(*args, **kwargs)
                    for check in state["checks"]:
                        check.update(state="pass", message="架空の全項目を照合")
                    return state, keys
                with patch("launchtower.snapshot", side_effect=completed_fixture):
                    preview = plan()
                    self.assertIn("confirmation", preview)
                    self.assertIn("1.1.0", str(preview["sections"]))
                    with self.assertRaises(ValueError):
                        plan(approve="wrong")
                    with patch("owner_auth._native", side_effect=ValueError("cancelled")):
                        with self.assertRaisesRegex(ValueError, "cancelled"):
                            plan(approve=preview["confirmation"])
                    self.assertEqual(plan()["next"], "approval")
                    with database(self.folder) as db:
                        launchtower.save_operation(db, release, "screen-approval", preview["confirmation"], "approved",
                                                   {"checked_by": "person", "sections": preview["sections"]})
                    self.assertIn("本人確認", plan()["owner_notice"])
                    with self.assertRaises(ValueError):
                        read("submission")
                    self.assertEqual(plan(approve=preview["confirmation"])["next"], "submission")
                    with self.assertRaises(ValueError):
                        self.run_command("submit", id=rid)
                    read("submission")
                    self.assertEqual(plan()["next"], "received")
                    with self.assertRaises(ValueError):
                        read("submission")
                with database(self.folder) as db:
                    self.assertEqual(len(launchtower.history(db, release, "screen-submission")), 1)
                    self.assertFalse(launchtower.history(db, release, "submit"))
                    target = fetch(db, "profiles", "sample-bar")["targets"]["ios"]
                    self.assertEqual(launchtower.saved_readbacks(db, target, release)["production_store"]["state"], "IN_REVIEW")

    def test_update_with_pack_and_ledger_to_screen_approval_without_api(self):
        import device_import
        from test_device_import import MEDIUM, IPAD, solid
        from ledger import record, save_config
        pack = self.folder.parent / "pack"
        capture = self.folder.parent / "capture"
        pack.mkdir()
        capture.mkdir()
        for index, size in enumerate((MEDIUM, IPAD), 1):
            (capture / f"{index:02d}.png").write_bytes(solid(*size, color=2))
        rid = self.adopt(pack=pack)["id"]
        url = "https://appstoreconnect.apple.com/apps/1234567890/distribution"
        def images(**kwargs):
            return device_import.run(rid, pack, "ios", ["ja"], {}, capture, locale="ja", **kwargs)
        images(reviewed=images()["review"]["value"])
        original = (pack / device_import.MANIFEST).read_bytes()
        artifact = dict(name="artifact", state="pass", sha256="c" * 64, format=".ipa", message="署名テスト用")
        with patch("stores.Apple", side_effect=AssertionError("no network")), patch("launchtower.artifact_status", return_value=artifact):
            with database(self.folder) as db:
                release = fetch(db, "releases", rid)
                profile = fetch(db, "profiles", release["app"])
                release.update(regions=["JP"], publication="manual", price="free", purchases=False)
                save_config(db, "releases", release)
                _, keys = launchtower.snapshot(db, profile, release)
                for name in ["metadata", "source", "build_preflight"]:
                    record(db, release, name, keys[name], "pass",
                           {"message": "テスト用監査の保存結果", "audit_complete": True, "findings": []})
            self.run_command("record-store-conditions", id=rid, source=url, values_json='{"regions":["JP"]}')
            for item in ("upload", "draft", "build_selection"):
                self.run_command("record-store-state", id=rid, item=item, version="1.1.0", build="7",
                                 source=url, value="complete", checked_by="person")
            def attest(name):
                self.run_command("attest", id=rid, check=name, outcome="pass", checked_by="person",
                                 evidence="架空の端末と管理画面", note=launchtower.MANUAL[name] + "を照合した")
            for name in launchtower.MANUAL.keys() - {"checklist"}:
                attest(name)
            report = self.run_command("update-status", id=rid)["update"]
            for identifier, row in self.rows(report).items():
                if identifier == "store.listing_text":
                    self.record(identifier, outcome=None, note=None,
                                values={"ja": {"subtitle": "新しいサブタイトル", "description": "一行目\n二行目"}})
                elif row["state"] != "ok":
                    self.record(identifier, outcome="not_applicable", note="架空アプリの機能と適用条件を照合し対象外")
            # One sentence cannot settle the whole checklist of an update: each question is answered first.
            with self.assertRaisesRegex(ValueError, "まとめて合格にできません"):
                attest("checklist")
            with database(self.folder) as db:
                release = fetch(db, "releases", rid)
                profile = fetch(db, "profiles", release["app"])
                state, _ = launchtower.snapshot(db, profile, release)
                for row in solo.questions(db, profile, release, state):
                    self.assertNotEqual("later", row["status"], row["question"]["id"])
                    if row["status"] == "open":
                        solo.keep(db, release, row["question"]["id"], row["stamp"], "ok")
            attest("checklist")
            plan = self.run_command("apple-screen", id=rid)["apple_screen"]
            self.assertIn("confirmation", plan, plan["hold"])
            self.assertEqual(plan["next"], "approval")
            self.assertIn("申告とQAの根拠", str(plan["sections"]))
        self.adopt(app="sample-bar", from_release=rid, reuse=["regions"], version="1.2.0", build="8",
                   published_version="1.1.0", metadata=None)
        with database(self.folder) as db:
            prior = fetch(db, "releases", rid)
            self.assertEqual(prior["pack"], str(pack))
            self.assertEqual(prior["metadata"], str(self.metadata))
            self.assertEqual(original, (pack / device_import.MANIFEST).read_bytes())
            self.assertFalse(launchtower.history(db, prior, "submit"))

    def test_next_version_is_new_and_copies_only_selected_fields(self):
        self.adopt()
        origin = "sample-bar/ios/1.1.0/7/production"
        values = dict(app="sample-bar", from_release=origin, reuse=["regions"], version="1.2.0", build="8",
                      published_version="1.1.0", metadata=None)
        self.adopt(**values)
        with self.assertRaises(ValueError):
            self.adopt(**values)
        with database(self.folder) as db:
            rows = [json.loads(row["data"]) for row in db.execute("SELECT data FROM releases ORDER BY id")]
            self.assertEqual(2, len(rows))
            self.assertEqual(str(self.metadata), rows[0]["metadata"])
            self.assertFalse(rows[1]["metadata"])
            self.assertFalse(rows[1]["first"])
            self.assertNotIn("intake", rows[1])

    def test_adopting_again_keeps_the_profile_and_saved_release_values(self):
        first = self.adopt()
        with database(self.folder) as db:
            before = fetch(db, "profiles", "sample-bar")
        again = self.adopt(app="sample-bar", name=None, repo=None, bundle=None, method=None, metadata=None)
        with database(self.folder) as db:
            self.assertEqual(before, fetch(db, "profiles", "sample-bar"))
            self.assertEqual(str(self.metadata), fetch(db, "releases", first["id"])["metadata"])
        self.assertEqual(first["id"], again["id"])
        with self.assertRaises(ValueError):
            self.adopt(app="sample-bar", bundle="dev.storegatetest.other")

    def test_a_recorded_problem_is_not_overwritten_by_the_automatic_diff(self):
        self.adopt()
        self.record("source.permission_diff", outcome="needs_change", note="説明文の言い回しが違う")
        report = self.run_command("update-status", id="sample-bar/ios/1.1.0/7/production")["update"]
        self.assertEqual("needs_change", self.rows(report)["source.permission_diff"]["state"])

    def test_a_folder_outside_git_registers_nothing(self):
        outside = self.folder.parent / "plain"
        outside.mkdir()
        with self.assertRaises(ValueError):
            self.adopt(repo=outside)
        with database(self.folder) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM profiles").fetchone())

    def test_a_name_without_a_latin_letter_takes_the_id_from_the_bundle(self):
        report = self.adopt(name="よるの1まい")
        self.assertEqual("bar/ios/1.1.0/7/production", report["id"])

    def test_the_new_version_must_differ_and_bad_input_is_refused(self):
        for extra in ({"version": "1.0"}, {"published_ref": "--output=x"}, {"name": None}):
            with self.assertRaises(ValueError):
                self.adopt(**extra)



class PublishedTextTests(unittest.TestCase):
    """The published files are read in one `git cat-file --batch`, and must read exactly as `git show` read them."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name).resolve() / "app"
        self.repo.mkdir()
        self.git("init", "-q")

    def git(self, *argv):
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false", *argv], check=True, capture_output=True).stdout

    def commit(self, files):
        for name, data in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.git("add", "-A")
        self.git("commit", "-qm", "published")
        return self.git("rev-parse", "HEAD").decode().strip()

    def test_batch_reads_what_git_show_reads(self):
        files = {"ios/Info.plist": PLIST.format(HEALTH).encode(), "with space/a b.plist": b"x\n",
                 "empty.entitlements": b"", "latin.xml": b"caf\xe9\r\n", "nested/deep/AndroidManifest.xml": b"<m/>" * 5000,
                 "-dash.plist": b"dash"}
        commit = self.commit(files)
        (self.repo / "link.plist").symlink_to("ios/Info.plist")
        self.git("add", "-A")
        self.git("commit", "-qm", "link")
        commit = self.git("rev-parse", "HEAD").decode().strip()
        names = [f"{commit}:{name}" for name in [*files, "link.plist"]]
        with patch("update.subprocess.run", wraps=subprocess.run) as run:
            batch = updating.blobs(self.repo, names)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(batch, {name: updating.git(self.repo, "show", name) for name in names})
        self.assertEqual(batch[f"{commit}:link.plist"], "ios/Info.plist")

    def test_a_missing_or_non_file_object_fails_the_whole_reading(self):
        commit = self.commit({"a.plist": b"a", "dir/b.plist": b"b"})
        for name in (f"{commit}:missing.plist", f"{commit}:dir", f"{commit}"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "公開版との差分を読めません"):
                updating.blobs(self.repo, [f"{commit}:a.plist", name])

    def test_a_name_with_a_line_break_is_read_one_by_one(self):
        commit = self.commit({"odd\nname.plist": b"odd", "plain.plist": b"plain"})
        names = [f"{commit}:odd\nname.plist", f"{commit}:plain.plist"]
        self.assertEqual(updating.blobs(self.repo, names), {names[0]: "odd", names[1]: "plain"})

    def test_nothing_to_read_runs_nothing(self):
        with patch("update.subprocess.run") as run:
            self.assertEqual(updating.blobs(self.repo, []), {})
        run.assert_not_called()

    def test_source_diff_from_a_subfolder_reads_the_subfolder(self):
        self.commit({"app/ios/Info.plist": PLIST.format(HEALTH + WRITE).encode(), "ios/Info.plist": PLIST.format("").encode()})
        self.git("tag", "v1")
        (self.repo / "app/ios/Info.plist").write_text(PLIST.format(HEALTH))
        diff = updating.source_diff(self.repo / "app", "ios", "v1")
        self.assertEqual(diff["removed"], {"purpose_strings": ["NSHealthUpdateUsageDescription"]})


if __name__ == "__main__":
    unittest.main()
