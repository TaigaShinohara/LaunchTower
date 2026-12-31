"""`go`: one sheet of answers, then the local work, then what is left for each side."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_owner_auth import simulated_owner
from unittest.mock import patch

import autopilot
import flight
import launchtower
import start as guide
import workflow

ANSWERS = {"default_language": "ja", "price_type": "free", "features": "none", "contact_public": "app", "tester_plan": "self",
           "play_account": "personal", "data": "local", "age": "general", "regulated": "none", "rights": "owned",
           "android_devices": "phone", "support": "reply"}


class GoTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.workspace = self.base / "workspace"
        self.workspace.mkdir()
        self.repo = self.app("timer", "com.example.timer", "Simple Timer")

    def app(self, folder, bundle, name, dependency=""):
        repo = self.base / folder
        manifest = repo / "app/src/main/AndroidManifest.xml"
        manifest.parent.mkdir(parents=True)
        manifest.write_text(f'<manifest><application android:label="{name}"/></manifest>')
        (repo / "app/build.gradle").write_text(
            f'android {{ defaultConfig {{\napplicationId "{bundle}"\nversionCode 3\nversionName "1.2.0"\n}} }}\n'
            f'dependencies {{ {dependency} }}\n')
        for argv in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x"]):
            subprocess.run(["git", "-C", str(repo), *argv], check=True)
        return repo

    def go(self, *argv):
        code, result = launchtower.run_parsed(launchtower.parse(
            ["--workspace", str(self.workspace), "go", *map(str, argv)]))
        return result["go"] if code == 0 else result

    def keys(self, page, part="questions"):
        return [item["key"] for item in page[part]]

    def register(self, repo=None, **changes):
        repo = repo or self.repo
        page = self.go(repo)
        answers = {key: value for key, value in {**ANSWERS, **changes}.items()
                   if key in self.keys(page) or key in changes}
        return self.go(repo, "--no-build", "--accept", page["confirmation"], "--answers-json", json.dumps(answers))

    # F03-06: 既定の言語が「その他」なら、掲載する言語を聞く。日本語を既定として登録しない。
    def test_another_default_language_asks_the_listing_languages_before_registering(self):
        page = self.go(self.repo)
        self.assertNotIn("locales", self.keys(page))
        again = self.register(default_language="other")
        self.assertEqual(("answers_needed", ["locales"]), (again["state"], self.keys(again)))
        self.assertEqual([], self.rows("profiles"))
        done = self.go(self.repo, "--no-build", "--accept", again["confirmation"], "--answers-json", json.dumps({"locales": "fr-FR"}))
        self.assertEqual("in_progress", done["state"])
        self.assertEqual(["fr-FR"], self.rows("profiles")[0]["targets"]["android"]["locales"])

    def rows(self, table):
        with launchtower.database(self.workspace) as db:
            return [json.loads(row["data"]) for row in db.execute(f"SELECT data FROM {table} ORDER BY id")]

    def test_one_reply_registers_the_app_and_divides_what_is_left(self):
        page = self.go(self.repo)
        self.assertEqual("answers_needed", page["state"])
        self.assertEqual([], self.rows("profiles"))
        shown = {row["key"]: row["value"] for row in page["recommended"]}
        self.assertEqual(("com.example.timer", "1.2.0", "3"), (shown["bundle"], shown["version"], shown["build"]))
        self.assertTrue(all(row["evidence"] for row in page["recommended"]))
        self.assertIn("com.example.timer", [row["value"] for row in page["fixed_after_creation"]])
        result = self.register()
        self.assertEqual("in_progress", result["state"])
        profile = self.rows("profiles")[0]
        self.assertEqual({"ads": "no", "ugc": "no", "ai": "no", "account_creation": "no", "app_access": "na",
                          "sensitive_content": "none"},
                         {key: profile["targets"]["android"]["declarations"][key] for key, _, _ in autopilot.FEATURES
                          if key != "purchases"})
        production = next(row for row in self.rows("releases") if row["track"] == "production")
        self.assertEqual(("reply", "phone"), tuple(production["intake"]["answers"][key] for key in ("support", "supported_devices")))
        self.assertIs(False, production["purchases"])
        agent = [item["code"] for item in result["left"]["agent"]]
        self.assertLess(agent.index("metadata"), agent.index("artifact"))
        self.assertIn("public_pages", agent)
        self.assertNotIn("listing_copy", agent)
        self.assertIn("contacts", [item["code"] for item in result["left"]["person"]])
        # Running it again asks nothing and changes no answer.
        self.assertEqual("in_progress", self.go("simple-timer", "--no-build")["state"])
        self.assertEqual(profile, self.rows("profiles")[0])

    def test_an_android_app_is_not_told_about_the_other_store(self):
        page = self.go(self.repo)
        # 有料のときだけ加わる「価格の基準の国」はApp Store ConnectのIDで答えるので、followups は語の点検から外す。
        shown = json.dumps({key: page[key] for key in ("recommended", "questions", "follows", "fixed_after_creation")},
                           ensure_ascii=False)
        for word in ("App Store", "Apple", "App Privacy", "Bundle ID"):
            self.assertNotIn(word, shown, word)
        # 両方のストアを選んだときだけの規則と、Appleだけの質問は出さない。
        self.assertFalse([text for text in page["follows"] if "パッケージ名を書かなければ" in text])
        self.assertNotIn("sku", self.keys(page, "followups"))
        self.assertIn("パッケージ名", [row["title"] for row in page["recommended"]])

    def test_nothing_is_saved_without_the_value_of_the_sheet_the_person_saw(self):
        answers = json.dumps(ANSWERS)
        for argv in (("--answers-json", answers), ("--accept", "0" * 12, "--answers-json", answers)):
            self.assertIn("--accept", self.go(self.repo, *argv)["error"])
        page = self.go(self.repo)
        (self.repo / "app/build.gradle").write_text('applicationId "com.example.other"\nversionCode 3\nversionName "1.2.0"\n')
        self.assertIn("確認値", self.go(self.repo, "--accept", page["confirmation"], "--answers-json", answers)["error"])
        self.assertEqual([], self.rows("profiles"))

    def test_a_partial_reply_asks_only_the_rest(self):
        page = self.go(self.repo)
        page = self.go(self.repo, "--accept", page["confirmation"], "--answers-json", json.dumps({"price_type": "paid", "features": "none"}))
        self.assertEqual("answers_needed", page["state"])
        self.assertIn("base_price", self.keys(page))
        self.assertFalse({"price_type", "features", "ads"} & set(self.keys(page)))
        self.assertEqual([], self.rows("profiles"))

    # P1-01: 登録済みアプリへの --answers-json は未回答だけを足す。決めた答えを変えなかったことを結果が言う。
    def test_answers_for_a_registered_app_say_what_was_not_changed(self):
        app = self.register()["app"]
        before = self.rows("profiles")[0]["targets"]["android"]["declarations"]
        self.assertEqual("local", before["data"])
        result = self.go(app, "--no-build", "--answers-json", json.dumps({"data": "transmitted"}))
        self.assertEqual(["data"], result["answers"]["kept_unchanged"])
        self.assertEqual([], result["answers"]["added"])
        self.assertEqual(before, self.rows("profiles")[0]["targets"]["android"]["declarations"])
        self.assertTrue(result["next"].startswith("すでに決めた答えは変えていません"), result["next"])
        self.assertIn("--review-declarations", result["next"])
        self.assertNotIn("answers", self.go(app, "--no-build"))

    # P1-11: 「当てはまるもの」の選択肢は、当てはまる場合の例で説明する。
    def test_each_choice_of_the_grouped_question_is_explained_by_a_case_where_it_applies(self):
        page = self.go(self.repo)
        options = next(item for item in page["questions"] if item["key"] == "features")["options"]
        hints = {option["value"]: option.get("hint", "") for option in options if option["value"] != "none"}
        self.assertEqual({"ads", "purchases", "ugc", "ai", "account_creation", "app_access", "sensitive_content"}, set(hints))
        for key, hint in hints.items():
            self.assertTrue(hint, key)
            for word in ("表示なし", "ログイン不要"):
                self.assertNotIn(word, hint, key)

    # P1-03・P1-04・P1-09: 確認票は、待ち時間・配信の前に確かめる国・ソースの状態・追加で作るものも見せる。確認値は変えない。
    def test_the_sheet_shows_the_waits_the_countries_the_source_and_what_is_made(self):
        page = self.go(self.repo)
        self.assertIn("GOOGLE-PLAY-PERSONAL-CLOSED-TEST", [row["id"] for row in page["waits"]])
        self.assertTrue(any("ブラジル" in text for text in page["region_notes"]), page["region_notes"])
        self.assertNotIn(page["source"]["state"], ("no_git", "no_commit"))
        shown = "".join(page["creates"])
        for word in ("初回の公開", "手動", "クローズドテスト", "update"):
            self.assertIn(word, shown)
        self.assertNotIn("notes", page)
        self.assertNotIn("Git管理でない", page["next"])

    def test_a_folder_without_git_is_said_on_the_sheet_and_the_source_step_does_not_ask_for_fixes(self):
        repo = self.base / "plain"
        (repo / "app/src/main").mkdir(parents=True)
        (repo / "app/src/main/AndroidManifest.xml").write_text('<manifest><application android:label="Plain"/></manifest>')
        (repo / "app/build.gradle").write_text('android { defaultConfig {\napplicationId "com.example.plain"\nversionCode 1\nversionName "1.0"\n} }\n')
        page = self.go(repo)
        self.assertEqual("no_git", page["source"]["state"])
        self.assertIn("本人に確かめて", page["next"])
        result = self.register(repo)
        source = next(item for item in result["left"]["agent"] if item["code"] == "source")
        self.assertEqual([], source["commands"])
        self.assertIn("Git管理", source["do"])
        self.assertNotIn("指摘を直し", source["do"])

    def test_a_folder_that_shows_no_app_is_said_on_the_sheet(self):
        empty = self.base / "empty"
        empty.mkdir()
        page = self.go(empty)
        self.assertIn("読み取れませんでした", page["notes"][0])

    # P1-03: 個人アカウントで「自分だけ」のとき、製品版の前の条件を登録後の結果が言う。
    def test_the_personal_closed_test_condition_is_said_after_registering_with_only_me(self):
        result = self.register()
        self.assertIn("12人以上が14日以上", result["tester_note"])
        self.assertNotIn("tester_note", self.register(self.app("org", "com.example.org", "Org"), play_account="organization"))

    # P1-10: 全バージョンをアーカイブした後は、戻し方を言う。
    def test_an_app_whose_versions_are_all_archived_says_how_to_bring_them_back(self):
        app = self.register()["app"]
        launchtower.run_parsed(launchtower.parse(["--workspace", str(self.workspace), "archive", app, "--app"]))
        for target in (app, self.repo):
            error = self.go(target, "--no-build")["error"]
            self.assertIn("アーカイブ済みのバージョンが 2 件", error)
            self.assertIn(f"archive {app} --app --restore", error)

    # P1-12: 空の名前は「今いるフォルダ」ではない。
    def test_an_empty_target_is_refused(self):
        for target in ("", "  "):
            self.assertIn("アプリのフォルダか", self.go(target)["error"])
        self.assertEqual([], self.rows("settings"))

    def test_undecided_addresses_and_unknown_features_are_refused(self):
        page = self.go(self.repo)
        for answers in ({"data": "pending"}, {"features": "none,ads"}, {"features": ""}, {"features": "location"},
                        {"data": ""}, {"play_account": " "}, {"tester_plan": ""},
                        {"support": "pending"}, {"bundle_confirm": "yes"}, {"contact_public": "person@example.com"}):
            result = self.go(self.repo, "--accept", page["confirmation"], "--answers-json", json.dumps(answers))
            self.assertIn("error", result, answers)
            self.assertNotIn("person@example.com", json.dumps(result))
        self.assertEqual(page["confirmation"], self.go(self.repo)["confirmation"])

    def test_a_feature_seen_in_the_source_is_not_hidden_in_the_group(self):
        repo = self.app("ads", "com.example.ads", "Ads", 'implementation "com.google.android.gms:play-services-ads:24.0.0"')
        page = self.go(repo)
        group = next(item for item in page["questions"] if item["key"] == "features")
        self.assertNotIn("ads", [option["value"] for option in group["options"]])
        self.assertIn("yes", [row["value"] for row in page["recommended"] if row["key"] == "ads"])

    def test_a_changed_id_is_shown_again_before_registering(self):
        page = self.go(self.repo)
        again = self.go(self.repo, "--accept", page["confirmation"], "--answers-json",
                        json.dumps({**{k: v for k, v in ANSWERS.items() if k in self.keys(page)}, "platforms": "ios", "bundle": "com.example.ios"}))
        self.assertEqual("answers_needed", again["state"])
        self.assertIn("sku", self.keys(again, "recommended"))
        self.assertEqual([], self.rows("profiles"))

    def test_the_next_app_is_not_asked_about_the_person_again(self):
        first = self.go(self.repo)
        self.register()
        other = self.app("notes", "com.example.notes", "Simple Notes")
        page = self.go(other)
        about_the_person = {"default_language", "play_account", "contact_public", "support"}
        self.assertLessEqual(about_the_person, set(self.keys(first)))
        self.assertFalse(about_the_person & set(self.keys(page)))
        shown = {row["key"]: row for row in page["recommended"]}
        self.assertEqual(["登録済みの「Simple Timer」と同じ"], shown["play_account"]["evidence"])
        # What the app does is never carried over.
        self.assertLessEqual({"data", "age", "features", "regulated", "rights"}, set(self.keys(page)))

    def test_accounts_that_differ_are_asked(self):
        def saved(name, kind):
            return {"id": name, "name": name, "repo": "/x", "targets": {"android": {"play_account": kind, "contact_public": "shared", "contact_ready": "ready"}}}
        known = autopilot.account_answers([saved("a", "personal"), saved("b", "organization")], [])
        self.assertNotIn("play_account", known)
        self.assertEqual("ready", known["contact_ready"][0])

    def run_with(self, checks, *argv):
        """Run `go` on a registered app with the engine's resume replaced: returns its result and the calls made."""
        if not self.rows("profiles"):
            self.register()
        calls, real = [], launchtower.execute

        def fake(folder, db, args, **rest):
            if args.command != "resume":
                return real(folder, db, args, **rest)
            calls.append(args)
            return {"resume": {"id": args.id, "state": "waiting", "steps": [], "progress": [],
                               "checks": [{"name": name, **(state if isinstance(state, dict) else {"state": state})}
                                          for name, state in checks.items()]}}
        with patch.object(launchtower, "execute", fake), patch.object(launchtower, "wait_for_host"):
            return self.go(self.repo, *argv), calls

    def test_the_build_waits_for_the_source_and_the_store_needs_its_own_flag(self):
        result, calls = self.run_with({"source": "blocked", "artifact": "pending"})
        self.assertIn("build_held", result)
        self.assertFalse([call for call in calls if call.build_missing or call.store or call.submit or call.apply_drafts])

    def test_only_manual_checks_left_allow_the_local_build_needed_for_testing(self):
        check = {"state": "blocked", "audit_complete": True, "message": "manual",
                 "findings": [{"id": "MANUAL-DEMO-ACCOUNT-UNVERIFIED", "severity": "critical", "title": "Demo"}]}
        _, calls = self.run_with({"source": check, "artifact": "pending"})
        self.assertTrue(any(call.build_missing for call in calls))
        self.assertFalse(any(call.store or call.submit or call.upload_build for call in calls))
        check["findings"].append({"id": "OTHER-ISSUE", "severity": "high", "title": "Fix"})
        _, calls = self.run_with({"source": check, "artifact": "pending"})
        self.assertFalse(any(call.build_missing for call in calls))

    def test_a_clean_source_is_built_without_touching_the_store(self):
        _, calls = self.run_with({"source": "pass", "artifact": "pending"})
        self.assertTrue([call for call in calls if call.build_missing])
        self.assertFalse([call for call in calls if call.store or call.submit or call.apply_drafts or call.upload_build])

    def test_to_store_passes_every_step_of_the_existing_run(self):
        _, calls = self.run_with({"source": "pass", "artifact": "pass"}, "--no-build", "--to-store")
        sent = [call for call in calls if call.store]
        self.assertEqual(2, len(sent))
        self.assertTrue(all(call.submit and call.apply_drafts and call.upload_build and not call.build_missing for call in sent))

    def test_the_same_version_on_another_track_uses_the_file_already_built(self):
        self.register()
        with launchtower.database(self.workspace) as db:
            closed = next(json.loads(row["data"]) for row in db.execute("SELECT data FROM releases ORDER BY id"))
            self.assertEqual("closed", closed["track"])
            launchtower.save_config(db, "releases", {**closed, "artifact": "/built/app.aab"})
        self.run_with({"source": "pass", "artifact": "pass"}, "--no-build")
        self.assertEqual(["/built/app.aab"] * 2, [row["artifact"] for row in self.rows("releases")])

    def test_one_version_that_fails_does_not_stop_the_other(self):
        self.register()
        real = launchtower.resume_release

        def failing(db, profile, release, *rest, **more):
            if release["track"] == "closed":
                raise ValueError("照合できません。")
            return real(db, profile, release, *rest, **more)
        with patch.object(launchtower, "resume_release", failing):
            result = self.go(self.repo, "--no-build")
        self.assertIn("照合できない版があります", result["next"])
        self.assertTrue(result["left"]["agent"])
        # 落ちた版は残りの作業の先頭に出る。
        first = result["left"]["agent"][0]
        self.assertEqual(("recheck", ["simple-timer/android/1.2.0/3/closed"]), (first["code"], first["releases"]))
        self.assertEqual("照合できません。", first["why"])

    def failing_go(self, error):
        self.register()
        with patch.object(launchtower, "resume_release", side_effect=error):
            return self.go(self.repo, "--no-build")

    def test_when_every_version_fails_the_result_does_not_say_nothing_is_left(self):
        result = self.failing_go(KeyError("secret-value"))
        self.assertEqual("unconfirmed", result["state"])
        self.assertIn("照合できない版があります", result["next"])
        self.assertNotIn("止まっている作業はありません", result["next"])
        entry, = result["left"]["agent"]
        self.assertEqual(2, len(entry["releases"]))
        self.assertTrue(entry["title"] and entry["do"] and entry["commands"])
        row = result["releases"][0]["progress"][-1]
        self.assertEqual(("unconfirmed", "KeyError"), (row["outcome"], row["error"]))
        # 例外の本文は出さない。
        self.assertNotIn("secret-value", json.dumps(result, ensure_ascii=False))

    def test_a_failure_says_its_kind_and_the_path_it_names(self):
        missing = self.failing_go(FileNotFoundError(2, "No such file or directory", "/Volumes/gone/app"))
        self.assertIn("対象：/Volumes/gone/app", missing["releases"][0]["progress"][-1]["message"])
        self.assertNotIn("No such file", json.dumps(missing))
        late = launchtower.failure_words(subprocess.TimeoutExpired(["tool", "--password", "x"], 5))
        self.assertIn("時間内", late["message"])
        self.assertNotIn("password", late["message"])
        self.assertEqual({"message": "理由です。"}, launchtower.failure_words(ValueError("理由です。")))

    def resume_with(self, answer, *argv):
        """Run `go` with the engine's resume answered by `answer(args)`: returns its result, the calls and the waits."""
        if not self.rows("profiles"):
            self.register()
        calls, real = [], launchtower.execute

        def fake(folder, db, args, **rest):
            if args.command != "resume":
                return real(folder, db, args, **rest)
            calls.append(args)
            return {"resume": {"id": args.id, "state": "waiting", "steps": [], "progress": [], "checks": [], **answer(args)}}
        with patch.object(launchtower, "execute", fake), patch.object(launchtower, "wait_for_host") as wait:
            return self.go(self.repo, *argv), calls, wait

    def test_a_failure_of_the_second_pass_keeps_what_the_first_found(self):
        step = {"code": "checklist", "title": "確認項目", "owner": "operator", "state": "waiting", "reason": "理由", "resume_when": "確認する"}

        def answer(args):
            if args.build_missing:
                raise TypeError("x")
            return {"steps": [step], "checks": [{"name": "source", "state": "pass"}, {"name": "artifact", "state": "pending"}]}
        result, calls, _ = self.resume_with(answer)
        closed = result["releases"][0]
        self.assertEqual("waiting", closed["state"])
        self.assertEqual(["理由 確認する"], closed["stops"])
        self.assertEqual("unconfirmed", closed["progress"][-1]["outcome"])
        self.assertEqual(["recheck", "checklist"], [item["code"] for item in result["left"]["agent"]])
        self.assertIn("照合できない版があります", result["next"])

    def test_a_build_that_did_not_succeed_is_not_started_again_for_the_next_track(self):
        stopped = {"check": "build", "outcome": "unconfirmed", "message": "ビルドできません。"}

        def answer(args):
            return {"progress": [stopped] if args.build_missing else [],
                    "checks": [{"name": "source", "state": "pass"}, {"name": "artifact", "state": "pending"}]}
        result, calls, wait = self.resume_with(answer)
        self.assertEqual(2, len(result["releases"]))
        self.assertEqual(1, len([call for call in calls if call.build_missing]))
        self.assertEqual(1, wait.call_count)
        # 2つめの版にも同じ理由を出す。
        self.assertEqual([[stopped], [stopped]], [row["progress"] for row in result["releases"]])
        # ストアへ進めるときは、2つめの版もビルドなしで流す。
        _, calls, wait = self.resume_with(answer, "--to-store")
        self.assertEqual([True, False], [call.build_missing for call in calls if call.store])
        self.assertEqual(1, wait.call_count)

    def test_the_stops_count_and_name_the_findings_instead_of_the_audit_output(self):
        from test_audit_text import GUARD, LISTING
        import audit_text
        said = audit_text.summary(GUARD)

        def answer(args):
            steps = [] if args.id.endswith("closed") else [
                {"code": "source", "title": "ソース", "owner": "ai", "state": "blocked", "reason": said, "resume_when": "直す。"}]
            return {"steps": steps, "checks": [{"name": "source", "state": "blocked", "message": GUARD},
                                               {"name": "metadata", "state": "blocked", "message": LISTING},
                                               {"name": "artifact", "state": "blocked", "message": "成果物がありません。"}]}
        result, _, _ = self.resume_with(answer, "--no-build")
        for row in result["releases"]:
            text = "\n".join(row["stops"])
            self.assertNotIn("== Launch Tower Guard ==", text)
            self.assertNotIn("== Metadata Audit ==", text)
            self.assertNotIn("fix.", text)
            # テストの版にも、指摘の件数が日本語で入る。同じ文は1回だけ。
            self.assertEqual(1, len([stop for stop in row["stops"] if stop.startswith(said)]), row["id"])
            self.assertIn(audit_text.summary(LISTING), row["stops"])
            self.assertIn("成果物がありません。", row["stops"])

    def test_a_missing_app_folder_is_said_first_and_nothing_else_is_run(self):
        self.register()
        self.repo.rename(self.base / "moved")
        with patch.object(launchtower, "resume_release") as resume:
            result = self.go("simple-timer", "--no-build")
        resume.assert_not_called()
        self.assertEqual("unconfirmed", result["state"])
        first = result["left"]["person"][0]
        self.assertEqual("app_folder", first["code"])
        self.assertIn(f"アプリのフォルダが見つかりません: {self.repo}", first["why"])
        self.assertEqual(2, len(first["releases"]))
        self.assertEqual([], result["left"]["agent"])
        self.assertIn(str(self.repo), result["releases"][0]["progress"][0]["message"])
        self.assertIn("アプリのフォルダが見つかりません", result["next"])

    def test_a_folder_that_cannot_be_read_is_not_called_missing(self):
        self.assertIsNone(launchtower.app_folder_problem(self.repo))
        with patch("os.scandir", side_effect=PermissionError(1, "Operation not permitted", str(self.repo))):
            code, title, message, how = launchtower.app_folder_problem(self.repo)
        self.assertEqual("unreadable", code)
        self.assertIn("読めません", message)
        self.assertNotIn("見つかりません", message)
        self.assertEqual("missing", launchtower.app_folder_problem(self.repo / "app/build.gradle")[0])

    def test_a_busy_mac_is_not_counted_and_one_failed_build_is_one_piece_of_work(self):
        def step(code, **more):
            return {"code": code, "title": code, "owner": "operator", "state": "waiting", "reason": "理由", "resume_when": "待つ", **more}

        def answer(busy, artifact_on_production=True):
            def made(args):
                closed = args.id.endswith("closed")
                steps = [step("build_failed")] if closed else [step("artifact")] if artifact_on_production else []
                return {"steps": steps + ([step("build_memory"), step("build_running")] if busy else [])}
            return made
        quiet, _, _ = self.resume_with(answer(False), "--no-build")
        busy, _, _ = self.resume_with(answer(True), "--no-build")
        self.assertEqual(quiet["next"], busy["next"])
        self.assertIn("エージェントの作業が1件", busy["next"])
        self.assertEqual(["artifact", "build_memory", "build_running"], [item["code"] for item in busy["left"]["agent"]])
        self.assertEqual([False, True, True], [item["optional"] for item in busy["left"]["agent"]])
        # 待つ理由は、版ごとの理由には残る。
        self.assertEqual(["理由 待つ"], busy["releases"][0]["stops"])
        # 成果物の工程を持つ版が無いときは、前回のビルドの失敗が唯一の手がかりなので残す。
        alone, _, _ = self.resume_with(answer(False, artifact_on_production=False), "--no-build")
        self.assertEqual(["build_failed"], [item["code"] for item in alone["left"]["agent"]])


class StoreScopeTests(unittest.TestCase):
    def setUp(self):
        simulated_owner(self)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        opened = launchtower.database(self.folder)
        self.db = opened.__enter__()
        self.addCleanup(opened.__exit__, None, None, None)
        self.target = {"platform": "ios", "bundle": "org.example.app", "store_id": "12", "locales": ["ja"], "build_method": "ci"}
        self.release = {"id": "a/ios/1/1/production", "app": "a", "platform": "ios", "version": "1", "build": "1",
                        "track": "production", "publication": "manual", "price": "free", "regions": ["JP"], "purchases": False}
        launchtower.save_config(self.db, "profiles", {"id": "a", "name": "App", "repo": str(self.folder), "targets": {"ios": self.target}})
        launchtower.save_config(self.db, "releases", self.release)

    def go(self, *flags):
        args = launchtower.parse(["go", "a", "--no-build", *flags])
        return launchtower.go(self.folder, self.db, args)["go"]

    def test_mismatched_binary_shows_its_version_and_stays_blocked(self):
        with patch("launchtower.verified_identity") as inspect:
            artifact = inspect.return_value
            artifact.bundle, artifact.version, artifact.build = self.target["bundle"], "2.0", "27"
            check = launchtower.artifact_status(self.target, dict(self.release, artifact="demo.ipa"))
            self.assertEqual("blocked", check["state"])
            self.assertIn("実物 2.0（ビルド 27）", check["message"])

    def test_retry_limits_local_work_to_reviewed_target(self):
        other = dict(self.release, id="a/ios/2/2/production", version="2", build="2")
        launchtower.save_config(self.db, "releases", other)
        with self.assertRaises(ValueError):
            self.go("--only-release", other["id"])
        with patch("launchtower.execute", return_value={"resume": {"state": "waiting", "steps": [
                {"code": "mac_setup", "owner": "owner", "title": "署名", "state": "waiting", "reason": "署名", "resume_when": "Xcodeを開く"}]}}) as run:
            result = self.go("--expected-release", other["id"], "--expected-release", self.release["id"],
                             "--only-release", other["id"])
            self.assertEqual([other["id"]], [r["id"] for r in result["releases"]])
            self.assertEqual(["署名 Xcodeを開く"], result["releases"][0]["stops"])
            self.assertEqual(1, run.call_count)

    def test_incomplete_or_changed_scope_stops_before_preparation(self):
        with patch("launchtower.fill_build_settings") as prepare:
            for flags in (["--draft-only"], ["--to-store", "--expected-release", self.release["id"]],
                          ["--to-store", "--draft-only", "--expected-release", "other"],
                          ["--to-store", "--draft-only", "--expected-release", self.release["id"], "--expected-release", "other"]):
                with self.subTest(flags=flags), self.assertRaises(ValueError):
                    self.go(*flags)
            prepare.assert_not_called()

    def test_draft_only_never_enters_submission_even_with_approval(self):
        from test_standing import Store
        store = Store()
        state = {**self.target, **self.release, "images": [], "checks": [], "intake": {}, "readbacks": {}, "store_conditions": {},
                 "workflow": {"default_phase": "production", "pending_audits": [], "phases": {"production": [
                     {"state": "waiting", "category": "store_wait", "code": "review", "owner": "store", "title": "審査",
                      "reason": "審査を待っています。", "resume_when": "結果を読む。"}]}}}
        with patch.multiple(launchtower, fill_build_settings=lambda *a: {}, version_warnings=lambda *a: {},
                            snapshot=lambda *a: (state, {}), testing_section=lambda *a: {}, attach_workflow=lambda *a: None,
                            auth_checks=lambda *a: [], capacity_checks=lambda *a: [], build_readiness=lambda *a: [],
                            device_choices=lambda *a: [], device_inventory=lambda *a: None, save_store_reading=lambda *a: None), \
                patch("start.missing_report", return_value={"missing": []}), \
                patch("launchtower.store_readback", return_value={"outcome": "observed"}) as read, \
                patch("launchtower.resume_release", wraps=launchtower.resume_release) as resume, \
                patch("launchtower.submit_with_saved_approval", return_value={"check": "submit"}) as submit:
            for mode in ("none", "saved", "changed", "standing"):
                if mode == "saved":
                    args = (self.db, self.release, "submit", store, state, {})
                    shown = launchtower.dispatch_store(*args)
                    saved = launchtower.dispatch_store(*args, approval=shown["confirmation"], save_approval=True)
                    self.assertEqual("approval_saved", saved["state"])
                if mode == "changed":
                    self.release["price"] = "JPY 500"
                    launchtower.save_config(self.db, "releases", self.release)
                if mode == "standing":
                    shown = launchtower.standing_approval(self.db, self.target, self.release)
                    launchtower.standing_approval(self.db, self.target, self.release, grant=shown["confirmation"])
                result = self.go("--to-store", "--draft-only", "--expected-release", self.release["id"])
                self.assertEqual("in_progress", result["state"], result)
                self.assertIn("下書き限定", result["store"])
                options = resume.call_args.args[3]
                self.assertTrue(options.store and options.upload_build and options.apply_drafts)
                self.assertFalse(options.submit)
                submit.assert_not_called()
            self.assertEqual(4, read.call_count)
            self.go("--to-store")
            submit.assert_called_once()

    def published(self, first, record=False):
        """`go` with this version's production phase starting with `first`, and no step of the engine run for real.
        `record` is the ledger's record that the publication was confirmed once."""
        state = {**self.target, **self.release, "images": [], "checks": [], "intake": {}, "readbacks": {}, "store_conditions": {},
                 "published_record": record}
        steps = [{"state": first, "category": first, "code": "complete" if first == "complete" else "review", "owner": "none",
                  "title": "工程", "reason": "理由", "resume_when": "次"}]
        # The launch pad as the engine builds it (`flight.flight`), so the reading is the one `list` gives the Mac app.
        state["workflow"] = {"default_phase": "production", "pending_audits": [], "phases": {"production": steps},
                             "flight": {"production": flight.flight("production", steps, [], workflow.NON_GATING, False, record, None)}}
        return patch.multiple(launchtower, fill_build_settings=lambda *a: {}, version_warnings=lambda *a: {},
                              snapshot=lambda *a: (state, {}), testing_section=lambda *a: {}, attach_workflow=lambda *a: None,
                              auth_checks=lambda *a: [], capacity_checks=lambda *a: [], build_readiness=lambda *a: [],
                              device_choices=lambda *a: [], device_inventory=lambda *a: None)

    def test_a_version_confirmed_as_published_is_left_out(self):
        with self.published("complete"), patch("launchtower.resume_release") as resume:
            for flags in ([], ["--to-store", "--draft-only", "--expected-release", self.release["id"]]):
                result = self.go(*flags)
                self.assertEqual(("complete", [], [self.release["id"]]),
                                 (result["state"], result["releases"], result["skipped_published"]))
                self.assertIn("公開を確認済み", result["next"])
            resume.assert_not_called()
            # 見ていない版や、もう無い版が混じる確認は、今までどおり止める。
            with self.assertRaises(ValueError):
                self.go("--to-store", "--draft-only", "--expected-release", self.release["id"], "--expected-release", "other")
        # R2-05: 公開を確かめた記録がある版は、ストアの読み取りが公開中でなくなっても（次の版に置き換わった後）、対象から外す。
        with self.published("waiting", record=True), patch("launchtower.resume_release") as resume:
            result = self.go()
            self.assertEqual(("complete", [], [self.release["id"]]),
                             (result["state"], result["releases"], result["skipped_published"]))
            resume.assert_not_called()
        # 公開の確認が済んでいない版は、今までどおり対象に入り、確認した一覧に無ければ止まる。
        with self.published("waiting"), patch("start.missing_report", return_value={"missing": []}):
            self.assertEqual([self.release["id"]], [row["id"] for row in self.go()["releases"]])
            with self.assertRaises(ValueError):
                self.go("--to-store", "--draft-only", "--expected-release", "other")

    # R5-04: 選んだ版が公開済みで、ほかに進行中の版があるときは「公開を確認済みのバージョンだけ」と言わない。
    def test_a_published_version_chosen_alone_does_not_say_everything_is_published(self):
        other = dict(self.release, id="a/ios/2/2/production", version="2", build="2")
        launchtower.save_config(self.db, "releases", other)
        both = ["--expected-release", self.release["id"], "--expected-release", other["id"]]
        with patch("launchtower.confirmed_published", side_effect=lambda db, profile, release: release["id"] == self.release["id"]), \
                patch("launchtower.fill_build_settings") as prepare:
            with self.assertRaises(ValueError) as refused:
                self.go(*both, "--only-release", self.release["id"])
            self.assertIn("公開を確認済み", str(refused.exception))
            self.assertIn("進行中のバージョンがほかにあります", str(refused.exception))
            prepare.assert_not_called()
        with patch("launchtower.confirmed_published", return_value=True):
            result = self.go(*both, "--only-release", self.release["id"])
            self.assertEqual(("complete", []), (result["state"], result["releases"]))
            self.assertIn("公開を確認済みのバージョンだけ", result["next"])

    # R5-01 / R5-02: 送ったかもしれない提出を「提出していません」と言わず、提出した結果に「何も書いていません」を並べない。
    def test_a_submission_that_may_have_been_sent_is_never_said_as_not_submitted(self):
        def said(outcome):
            return launchtower.store_written(self.db, self.release, [{"check": "store", "outcome": "observed"},
                                                                     {"check": "submit", "outcome": outcome}])
        self.assertEqual(["ストアには何も書いていません。いま書き込める工程がないためです。", "審査には提出していません。"],
                         said("unconfirmed")[0])
        for kept in ("running", "unknown", "requested"):
            launchtower.save_operation(self.db, self.release, "submit", "s", kept, {})
            for outcome in ("unconfirmed", "reconciliation_required"):
                self.assertEqual(([launchtower.SUBMIT_MAYBE_SENT], False), said(outcome), (kept, outcome))
            # 承認が要るだけの結果は、今までどおり「提出していません」。
            self.assertEqual("審査には提出していません。", said("confirmation_required")[0][-1], kept)
        self.assertIn("もう一度提出せず", launchtower.SUBMIT_MAYBE_SENT)
        launchtower.save_operation(self.db, self.release, "submit", "s", "received", {})
        self.assertEqual(([launchtower.SUBMIT_NOT_MATCHED], False), said("reconciliation_required"))
        self.assertEqual((["審査への提出を、ストアが受け付けたことを確かめました。"], True), said("received"))
        self.assertEqual((["審査への提出を送りました。受け付けは、次にストアを読んだときに確かめます。"], True), said("requested"))
        for kept in ("rejected", "not_sent", "closed_by_rejection"):
            launchtower.save_operation(self.db, self.release, "submit", "s", kept, {})
            self.assertEqual("審査には提出していません。", said("unconfirmed")[0][-1], kept)
            self.assertIn("ストアには何も書いていません", said("unconfirmed")[0][0], kept)

    def test_the_store_sentence_does_not_say_nothing_was_written_when_that_is_not_known(self):
        answers, calls = {}, []

        def resume(*a, **k):
            calls.append(1)
            if answers.get("breaks") and len(calls) % 2 == 0:
                raise ValueError("途中で読めなくなりました。")
            return {"resume": {"state": "waiting", "steps": [], "checks": [], "progress": answers["progress"]}}
        with self.published("waiting"), patch("start.missing_report", return_value={"missing": []}), \
                patch("launchtower.execute", side_effect=resume):
            launchtower.save_operation(self.db, self.release, "submit", "s", "requested", {})
            answers["progress"] = [{"check": "store", "outcome": "observed"},
                                   {"check": "submit", "outcome": "unconfirmed", "message": "読めません。"}]
            unsure = self.go("--to-store")
            self.assertNotIn("書いた工程はありません", unsure["store"])
            self.assertNotIn("進めました", unsure["store"])
            self.assertIn("ストアへ書いたかどうか分からないバージョンがあります", unsure["store"])
            self.assertEqual([launchtower.SUBMIT_MAYBE_SENT], unsure["releases"][0]["store_written"])
            # 2回目の実行が途中で落ちたバージョンも、同じく言い切らない。
            answers.update(breaks=True, progress=[{"check": "store", "outcome": "observed"}])
            calls.clear()
            broken = self.go("--to-store")
            self.assertIn("分かりません", broken["releases"][0]["store_written"][0])
            self.assertNotIn("書いた工程はありません", broken["store"])
            self.assertIn("ストアへ書いたかどうか分からないバージョンがあります", broken["store"])
            # 何も送っていないと分かる実行は、今までどおり言う。
            launchtower.save_operation(self.db, self.release, "submit", "s", "not_sent", {})
            answers.update(breaks=False)
            self.assertIn("ストアへ書いた工程はありません", self.go("--to-store")["store"])

    def test_what_was_written_to_the_store_is_said_from_what_the_ledger_holds(self):
        def said(progress):
            return launchtower.store_written(self.db, self.release, progress)
        lines, wrote = said([{"check": "store", "outcome": "unconfirmed"}])
        self.assertEqual((1, False), (len(lines), wrote))
        self.assertIn("ストアには何も書いていません。ストアの状態を読み取れていない", lines[0])
        self.assertIn("いま書き込める工程がない", said([{"check": "store", "outcome": "observed"}])[0][0])
        # 台帳に読み戻しの記録が無いものを、保存したとは言わない。
        tried = [{"check": "upload_build", "outcome": "processing"}, {"check": "apple_draft", "outcome": "draft_verified"},
                 {"check": "review_draft", "outcome": "checked"}, {"check": "play_edit", "outcome": "checked"}]
        lines, wrote = said(tried)
        self.assertFalse(wrote)
        self.assertEqual(4, len(lines))
        self.assertTrue(all("いません" in line or "待っています" in line for line in lines), lines)
        launchtower.save_operation(self.db, self.release, "upload-build", "a", "requested", {})
        launchtower.save_operation(self.db, self.release, "listing-draft", "b", "partial",
                                   {"skipped": ["review_contact", "review_notes", "new_item"], "required": ["review_contact"]})
        launchtower.save_operation(self.db, self.release, "review-draft", "c", "verified", {})
        launchtower.save_operation(self.db, self.release, "play-edit", "d", "validated", {"edit": "e1"})
        lines, wrote = said([*tried[:3], {**tried[3], "skipped": ["play_contact"]}])
        self.assertTrue(wrote)
        self.assertIn("送信済み", lines[0])
        self.assertEqual("掲載の下書きを、一部だけ保存しました。送っていない項目: 審査の連絡先、審査メモ、ほかの項目。", lines[1])
        self.assertIn("提出はしていません", lines[2])
        self.assertEqual("Playの編集に内容を入れて、検証しました。確定も送信もしていません。送っていない項目: 連絡先。", lines[3])
        self.assertNotIn("e1", "".join(lines))
        self.assertIn("保存できていません", said([{"check": "apple_draft", "outcome": "unconfirmed", "message": "x"}])[0][0])
        self.assertEqual(["審査には提出していません。"], said([{"check": "upload_build", "outcome": "build_verified"},
                                                    {"check": "submit", "outcome": "confirmation_required"}])[0][1:])

    def test_the_store_sentence_says_it_went_forward_only_when_a_step_did(self):
        answers = {}
        with self.published("waiting"), patch("start.missing_report", return_value={"missing": []}), \
                patch("launchtower.execute", side_effect=lambda *a, **k: {"resume": {"state": "waiting", "steps": [], "checks": [],
                                                                                    "progress": answers["progress"]}}):
            answers["progress"] = [{"check": "store", "outcome": "unconfirmed", "message": "読めません。"}]
            nothing = self.go("--to-store", "--draft-only", "--expected-release", self.release["id"])
            self.assertNotIn("進めました", nothing["store"])
            self.assertIn("下書き限定", nothing["store"])
            self.assertIn("ストアには何も書いていません", nothing["releases"][0]["store_written"][0])
            launchtower.save_operation(self.db, self.release, "review-draft", "c", "verified", {})
            answers["progress"] = [{"check": "store", "outcome": "observed"}, {"check": "review_draft", "outcome": "checked"}]
            some = self.go("--to-store", "--draft-only", "--expected-release", self.release["id"])
            self.assertIn("進めました", some["store"])
            self.assertEqual(1, len(some["releases"][0]["store_written"]))
            # ストアへ進めない実行には、この欄を付けない。
            self.assertNotIn("store_written", self.go()["releases"][0])

    def test_submit_and_publish_confirmations_are_not_interchangeable(self):
        from test_standing import Store
        from stores import StoreError
        store = Store()
        state = {**self.target, **self.release, "checks": [], "images": []}

        def dispatch(action, **options):
            return launchtower.dispatch_store(self.db, self.release, action, store, state, {}, **options)
        for action, other in (("submit", "publish"), ("publish", "submit")):
            digest = dispatch(action)["confirmation"]
            with self.assertRaises(StoreError):
                dispatch(other, approval=digest)
        self.assertEqual([], store.sent)


class HandoffTests(unittest.TestCase):
    def step(self, code, owner, **more):
        return {"code": code, "title": code, "owner": owner, "state": "waiting", "reason": "理由", "resume_when": "確認する", **more}

    def test_each_side_gets_its_own_work_and_the_same_work_is_listed_once(self):
        steps = [self.step("checklist", "operator"), self.step("authentication", "operator"), self.step("review", "store"),
                 self.step("qa", "ai", command=["qa", "x"]), self.step("approval", "owner"), self.step("old", "ai", state="complete")]
        rows = [({"id": name, "app": "a"}, {}, steps) for name in ("a/1", "a/2")]
        left = autopilot.handoff(rows)
        # P1-06: キーを設定していないアプリの「ストアAPIの認証参照」は、なくても進められるので数えず、後ろに並ぶ。
        self.assertEqual({"agent": ["qa", "checklist"], "person": ["approval", "approval", "authentication"], "store": ["review"]},
                         {side: [item["code"] for item in items] for side, items in left.items()})
        self.assertTrue(left["person"][-1]["optional"])
        self.assertTrue(left["person"][-1]["do"].startswith("おすすめ（なくても進められます）"))
        play, = autopilot.handoff([({"id": "a/3", "app": "a", "platform": "android"}, {}, [self.step("authentication", "operator")])])["person"]
        self.assertTrue(play["do"].startswith("APIで自動照会したい場合だけ"))
        self.assertEqual(["a/1", "a/2"], left["store"][0]["releases"])
        self.assertIn("エージェントの作業が2件", autopilot.outcome(left))
        self.assertIn("本人の作業（2件）", autopilot.outcome(left))

    def test_a_store_key_that_was_set_up_or_is_needed_now_stays_required(self):
        release = {"id": "a/1", "app": "a"}
        for target, step, flags in (({"auth_env": "KEY"}, {}, {}), ({"play_staging": True}, {}, {}),
                                    ({}, {"state": "blocked"}, {}), ({}, {}, {"to_store": True})):
            with self.subTest(target=target, step=step, flags=flags):
                item, = autopilot.handoff([(release, target, [self.step("authentication", "operator", **step)])], **flags)["person"]
                self.assertFalse(item["optional"])
                self.assertEqual(autopilot.PERSON_HOW["authentication"], item["do"])

    # P1-07: 開始時の確認リストの残りには、答える手段を付ける。
    def test_the_open_items_of_the_opening_checklist_come_with_the_way_to_answer(self):
        step = self.step("intake_production", "owner", check_category="decision")
        item, = autopilot.handoff([({"id": "a/1", "app": "a"}, {}, [step])])["person"]
        self.assertEqual(["intake a/1"], item["commands"])
        self.assertIn("--answers-json", item["do"])
        self.assertTrue(item["optional"])

    # P1-04・P1-05: 直す指摘がないとき、読めない案を返すときは fix-plan を付けない。
    def test_the_source_step_says_what_fits_the_project_and_the_reason(self):
        release = {"id": "a/1", "app": "a"}
        def agent(target, **more):
            item, = autopilot.handoff([(release, target, [self.step("source", "operator", **more)])])["agent"]
            return item
        for target in ({}, {"build_method": "flutter"}, {"build_method": "xcode"}):
            self.assertEqual(["fix-plan a/1"], agent(target)["commands"], target)
        gradle = agent({"build_method": "gradle"})
        self.assertEqual(["resume a/1"], gradle["commands"])
        self.assertIn("fix の行", gradle["do"])
        no_git = agent({"build_method": "flutter"}, cause="no_git")
        self.assertEqual([], no_git["commands"])
        self.assertIn("Git管理", no_git["do"])
        self.assertIn("本人に確かめ", no_git["do"])

    def test_approval_is_separate_for_each_action_and_release_in_both_orders(self):
        from workflow import publish_approval
        rows = [({"id": name, "app": "a"}, {}, [publish_approval(name, action)])
                for name, action in (("a/1", "submit"), ("a/2", "publish"), ("a/3", "submit"))]
        for order in (rows, rows[::-1]):
            items = autopilot.handoff(order)["person"]
            self.assertEqual(3, len(items))
            for item in items:
                identifier, = item["releases"]
                command, = item["commands"]
                action = "publish" if identifier == "a/2" else "submit"
                self.assertEqual(f"approval-packet {identifier} --action {action}", command)
                self.assertIn("本番公開" if action == "publish" else "審査に提出", item["do"])

    def test_undecided_listing_and_pages_stay_with_the_person(self):
        steps = [self.step("listing_copy", "owner"), self.step("public_pages", "owner")]
        undecided = autopilot.handoff([({"id": "a", "app": "a"}, {"public_pages": "undecided"}, steps)])
        self.assertEqual(2, len(undecided["person"]))
        decided = autopilot.handoff([({"id": "a", "app": "a"}, {"public_pages": "github_pages", "listing_copy": "draft"}, steps)])
        self.assertEqual(2, len(decided["agent"]))

    def test_waiting_for_this_mac_is_not_counted_as_work(self):
        steps = [self.step("checklist", "operator"), self.step("build_memory", "operator"), self.step("build_running", "operator")]
        left = autopilot.handoff([({"id": "a/1", "app": "a"}, {}, steps)])
        self.assertEqual([False, True, True], [item["optional"] for item in left["agent"]])
        self.assertIn("エージェントの作業が1件", autopilot.outcome(left))

    def test_an_audit_is_cut_down_to_the_findings(self):
        text = ("== Guard ==\n  [HIGH]     APPLE-EXPORT-COMPLIANCE-MISSING  not set\n      fix. x\n"
                "[HIGH] in 15 days. Indonesia. Regulation (mandatory 2026-12-31)\n")
        self.assertEqual("APPLE-EXPORT-COMPLIANCE-MISSING not set", autopilot.short("source", text))


class RequestTests(unittest.TestCase):
    """What the Mac app hands to an AI assistant for the next step: a text to paste and a folder to open."""
    RELEASE = {"id": "timer/ios/1.0/3/production", "app": "timer", "platform": "ios", "version": "1.0", "build": "3"}
    FINDING = "== Guard ==\n  [HIGH]     APPLE-EXPORT-COMPLIANCE-MISSING  not set\n      fix. x\n"

    def step(self, code, state="blocked", owner="operator", reason=None):
        return {"code": code, "title": code, "owner": owner, "state": state, "reason": reason or self.FINDING, "resume_when": "確認する"}

    def test_a_finding_becomes_a_text_with_the_commands_of_this_engine_and_ledger(self):
        with tempfile.TemporaryDirectory() as folder:
            found = autopilot.request(self.step("source"), self.RELEASE, {}, "Simple Timer", folder, Path(folder, "w s"))
        self.assertEqual(folder, found["folder"])
        tool = f"python3 {Path(autopilot.__file__).resolve().with_name('launchtower.py')} --workspace '{folder}/w s' "
        lines = found["text"].splitlines()
        self.assertEqual("Simple Timer の App Store（iOS）向けのソースコードの指摘を、Launch Tower の手順で直してください。", lines[0])
        self.assertIn("バージョン: 1.0（ビルド 3）", lines)
        self.assertIn("止まっている理由: APPLE-EXPORT-COMPLIANCE-MISSING not set", lines)
        self.assertIn("進め方: " + autopilot.HOW["source"][1], lines)
        self.assertIn(tool + "fix-plan timer/ios/1.0/3/production", lines)
        self.assertIn(tool + "go timer --no-build", lines)
        self.assertEqual(["- " + rule for rule in autopilot.REQUEST_RULES], lines[-len(autopilot.REQUEST_RULES):])
        self.assertNotIn("--to-store", found["text"])

    def test_a_project_fix_plan_cannot_read_is_sent_to_the_audit_output(self):
        found = autopilot.request(self.step("source"), self.RELEASE, {"build_method": "gradle"}, "Simple Timer")
        self.assertNotIn("fix-plan", found["text"])
        self.assertIn("launchtower.py resume timer/ios/1.0/3/production", found["text"])
        self.assertIn("fix の行", found["text"])

    def test_only_work_the_audits_settle_is_handed_over(self):
        self.assertEqual({"source", "build_preflight", "metadata", "screenshots"}, set(autopilot.ASKED))
        self.assertLessEqual(set(autopilot.ASKED), set(autopilot.HOW))
        for code in ("account", "artifact", "public_pages", "review_feedback", "listing_copy", "approval"):
            with self.subTest(code=code):
                self.assertIsNone(autopilot.request(self.step(code), self.RELEASE, {"listing_copy": "draft"}, "T"))

    def test_an_audit_that_has_not_run_or_has_passed_is_not_handed_over(self):
        for state in ("waiting", "ready", "complete"):
            with self.subTest(state=state):
                self.assertIsNone(autopilot.request(self.step("source", state), self.RELEASE, {}, "T"))
        # Pictures that are not there yet are work, not a finding.
        self.assertIn("text", autopilot.request(self.step("screenshots", "waiting", reason="画像がありません"), self.RELEASE, {}, "T"))
        self.assertIsNone(autopilot.request(self.step("screenshots", "complete"), self.RELEASE, {}, "T"))

    def test_the_persons_own_step_is_not_handed_over(self):
        self.assertIsNone(autopilot.request(self.step("source", owner="owner"), self.RELEASE, {}, "T"))
        unsigned = self.step("artifact", reason=autopilot.UNSIGNED + "。")
        self.assertIsNone(autopilot.request(unsigned, self.RELEASE, {}, "T"))

    def test_the_listing_request_names_the_folder_the_languages_and_the_rules(self):
        with tempfile.TemporaryDirectory() as folder:
            listing, pack = Path(folder, "listing"), Path(folder, "pack")
            listing.mkdir()
            release = {**self.RELEASE, "platform": "android", "metadata": str(listing), "pack": str(pack)}
            target = {"locales": ["ja-JP", "en-US"], "listing_copy": "draft", "listing_tone": "polite"}
            found = autopilot.request(self.step("metadata"), release, target, "T", folder)
            lines = found["text"].splitlines()
            self.assertEqual(str(listing), found["folder"])
            self.assertEqual("T の Google Play向けの紹介文を、Launch Tower の手順で用意してください。", lines[0])
            self.assertIn(f"紹介文のフォルダ: {listing}", lines)
            self.assertIn("掲載する言語: ja-JP、en-US", lines)
            self.assertIn("文体: 丁寧", lines)
            for rule in guide.listing_copy.RULES:
                self.assertIn(rule, found["text"])
            # Without a workspace the commands use the default one, and a step with no command names only the check.
            self.assertIn(f"python3 {Path(autopilot.__file__).resolve().with_name('launchtower.py')} go timer --no-build", lines)
            self.assertNotIn("使うコマンド:", lines)
            # A folder that is not there is not offered.
            shots = autopilot.request(self.step("screenshots", "waiting"), release, target, "T", folder)
            self.assertNotIn("folder", shots)
            self.assertIn("device-capture --help", shots["text"])
            # The person who writes the listing gets the folder and no text.
            self.assertEqual({"folder": str(listing)}, autopilot.request(self.step("metadata"), release, {**target, "listing_copy": "self"}, "T"))
            self.assertIsNone(autopilot.request(self.step("metadata"), {**release, "metadata": str(pack)}, {"listing_copy": "self"}, "T"))

    def test_the_first_line_uses_the_words_of_the_mac_app(self):
        # The Mac app shows the first line of the text under its own title for the step, so both name the work alike.
        screen = Path(autopilot.__file__).resolve().parent.parent.joinpath("desktop", "Sources", "SimpleStatus.swift").read_text(encoding="utf-8")
        self.assertEqual(set(autopilot.ASKED), set(autopilot.LEAD))
        for code, (what, verb) in autopilot.LEAD.items():
            with self.subTest(code=code):
                self.assertIn(f'case "{code}": AskWords(title: "{what}を', screen)
                first = autopilot.request(self.step(code), self.RELEASE, {}, "T")["text"].splitlines()[0]
                self.assertEqual(f"T の App Store（iOS）向けの{what}を、Launch Tower の手順で{verb}ください。", first)

    def test_the_view_puts_the_request_on_the_next_step_only(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as folder:
            db = sqlite3.connect(Path(folder, "delivery.sqlite3"))
            self.addCleanup(db.close)
            state = {"app": "Simple Timer", "repo": folder, "workflow": {"journey": {
                "production": {"next": self.step("source")}, "test": {"next": self.step("account")}, "closed": {"next": None}}}}
            launchtower.attach_requests(db, {}, self.RELEASE, state)
            trips = state["workflow"]["journey"]
            # SQLite names the ledger by its real path, which differs from the temporary folder's name behind a link (macOS).
            self.assertIn(f"--workspace {Path(folder).resolve()} fix-plan", trips["production"]["next"]["ask"]["text"])
            self.assertIn("Simple Timer の ", trips["production"]["next"]["ask"]["text"])
            self.assertNotIn("ask", trips["test"]["next"])
            key = trips["production"]["next"]["handoff_key"]
            self.assertRegex(key, r"^[a-f0-9]{64}$")
            launchtower.attach_requests(db, {}, self.RELEASE, state)
            self.assertEqual(key, trips["production"]["next"]["handoff_key"])
            launchtower.attach_requests(db, {}, self.RELEASE, state, {"source": "changed"})
            self.assertNotEqual(key, trips["production"]["next"]["handoff_key"])
            launchtower.attach_requests(db, {}, {**self.RELEASE, "id": "other"}, state)
            self.assertNotEqual(key, trips["production"]["next"]["handoff_key"])
            memory = sqlite3.connect(":memory:")
            self.addCleanup(memory.close)
            bare = {"workflow": {"journey": {"production": {"next": self.step("source")}}}}
            launchtower.attach_requests(memory, {}, self.RELEASE, bare)
            text = bare["workflow"]["journey"]["production"]["next"]["ask"]["text"]
            self.assertNotIn("--workspace", text)
            self.assertIn("timer の ", text)


class QuestionTests(unittest.TestCase):
    """What the Mac app's simple view asks on its own screen: one open question of the step, as two or three buttons."""
    RELEASE = {"id": "timer/ios/1.0/3/production", "app": "timer", "platform": "ios", "version": "1.0", "build": "3"}

    def profile(self, **target):
        return {"id": "timer", "name": "Simple Timer", "repo": "/nowhere",
                "targets": {"ios": {"platform": "ios", "bundle": "com.example.timer", "build_method": "xcode", **target}}}

    def ask(self, code, state="blocked", **target):
        return autopilot.question({"code": code, "state": state}, self.profile(**target), self.RELEASE)

    def test_an_undecided_answer_is_asked_with_its_own_choices(self):
        found = self.ask("public_pages", public_pages="later")
        self.assertEqual(("pages_place", "ポリシーとサポートのページを、どこに置きますか？"), (found["key"], found["title"]))
        self.assertEqual(["existing", "github_pages", "own_site"], [item["value"] for item in found["options"]])
        self.assertEqual(found, self.ask("public_pages"))  # an answer that was never given is as open as "later"
        self.assertEqual(["draft", "self"], [item["value"] for item in self.ask("listing_copy", listing_copy="later")["options"]])
        self.assertEqual(["self", "others"], [item["value"] for item in self.ask("testers", tester_plan="pending")["options"]])
        contact = self.ask("contacts", contact_public="pending")
        self.assertEqual(["app", "shared", "personal"], [item["value"] for item in contact["options"]])
        self.assertIn("ストアに表示されます", contact["detail"])
        self.assertNotIn("detail", found)

    def test_a_follow_up_goes_to_the_sheet_and_a_settled_step_asks_nothing(self):
        # The place is decided; whether the pages are live is answered on the sheet with every open question.
        self.assertEqual({"key": "pages_connect", "options": []},
                         self.ask("public_pages", "waiting", public_pages="github_pages", public_pages_status="planned"))
        self.assertEqual({"key": "pages_status", "options": []},
                         self.ask("public_pages", "waiting", public_pages="own_site", public_pages_status="planned"))
        self.assertEqual("contact_private", self.ask("contacts", contact_public="shared")["key"])
        self.assertIsNone(self.ask("public_pages", public_pages="existing", public_pages_status="live", public_pages_connect="gh_login"))
        self.assertIsNone(self.ask("listing_copy", listing_copy="self"))
        self.assertIsNone(self.ask("public_pages", "complete", public_pages="later"))
        self.assertIsNone(self.ask("account"))

    def test_the_buttons_are_the_choices_of_the_question_without_decide_later(self):
        self.assertEqual(set(autopilot.QUESTIONS), set(launchtower.DECIDED))
        for code, (keys, title, _, words) in autopilot.QUESTIONS.items():
            with self.subTest(code=code):
                choices = [item["value"] for item in guide.FIELDS[keys[0]]["options"]]
                self.assertEqual(set(words), set(choices) - autopilot.UNDECIDED)
                self.assertTrue(2 <= len(words) <= 3 and title.endswith("？"))
                self.assertTrue(all(key in guide.TRACKED for key in keys))
                # Every button is short enough for the screen, and none is an address, a URL or a code.
                self.assertTrue(all(0 < len(label) <= 12 and "@" not in label and "://" not in label for label in words.values()))

    def test_a_choice_without_words_sends_the_person_to_the_sheet(self):
        longer = [*guide.FIELDS["tester_plan"]["options"], {"value": "team", "label": "社内の全員"}]
        with patch.dict(guide.FIELDS["tester_plan"], {"options": longer}):
            self.assertEqual({"key": "tester_plan", "options": []}, self.ask("testers", tester_plan="pending"))

    def test_the_view_puts_the_question_on_the_next_step_and_the_answer_settles_it(self):
        with tempfile.TemporaryDirectory() as folder, launchtower.database(Path(folder)) as db:
            launchtower.save_config(db, "profiles", self.profile(public_pages="later"))
            state = {"workflow": {"journey": {
                "production": {"next": {"code": "public_pages", "state": "blocked"}},
                "test": {"next": {"code": "account", "state": "waiting"}}, "closed": {"next": None}}}}
            launchtower.attach_requests(db, {}, self.RELEASE, state)
            trips = state["workflow"]["journey"]
            self.assertEqual("pages_place", trips["production"]["next"]["question"]["key"])
            self.assertNotIn("question", trips["test"]["next"])
            # The same answer the sheet would save: only the question's own key, and the question is not asked again.
            profile = launchtower.fetch(db, "profiles", "timer")
            updated, added, kept = guide.apply_missing(profile, self.RELEASE, {"pages_place": "github_pages"})
            self.assertEqual((["ios.public_pages"], []), (added, kept))
            self.assertEqual("pages_connect", autopilot.question({"code": "public_pages", "state": "waiting"}, updated, self.RELEASE)["key"])


if __name__ == "__main__":
    unittest.main()
