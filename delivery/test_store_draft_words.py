"""What a store draft and a saved approval say back: the items a draft could not send, with the way to get them there,
the sentence each store step answers with, and an approval that can be taken back before it is used."""
import argparse
import json
import tempfile
import unittest
from test_owner_auth import simulated_owner
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import autopilot
from launchtower import ROOT, database, dispatch_store, execute, save_config, save_operation, snapshot
from ledger import history
from submission import (DRAFT_LEFT, draft_left, draft_left_message, listing_draft_digest, saved_approvals,
                        store_result_message, withdraw_approval)
from workflow import draft_steps


class MockStore:
    def __init__(self):
        self.remote = {"app": "12", "build": "1", "state": "draft"}
        self.calls = 0

    def status(self, release):
        return dict(self.remote)

    def describe(self, action, release, remote):
        return {"effect": action}

    def apply(self, action, remote, operation):
        self.calls += 1
        self.remote["state"] = "in_review"

    def reconciled(self, action, before, remote, release, operation):
        return remote["state"] == "in_review" and remote["build"] == release["build"]


@contextmanager
def workspace():
    with tempfile.TemporaryDirectory() as folder:
        with database(Path(folder)) as db:
            yield Path(folder), db


class DraftLeftTests(unittest.TestCase):
    def test_every_required_item_has_its_own_words_and_way(self):
        from launchtower import REQUIRED_DRAFT
        for item in REQUIRED_DRAFT:
            if item == "export_compliance":
                continue
            self.assertIn(item, DRAFT_LEFT)
        rows = draft_left(REQUIRED_DRAFT)
        # Encryption that needs documents is declared on the store's screen and never keeps the draft open.
        self.assertNotIn("export_compliance", [row["item"] for row in rows])
        self.assertEqual(len(rows), len({row["title"] for row in rows}))

    def test_the_words_carry_no_variable_no_command_and_no_value(self):
        text = draft_left_message(draft_left(["review_contact", "review_signin", "categories", "price"]))
        for word in ("LAUNCHTOWER_", "STOREGATE_", "環境変数", "認証ランナー", "start --", "--missing", "apple_declarations", "@"):
            self.assertNotIn(word, text)
        self.assertIn("審査の連絡先", text)
        self.assertIn("App Store Connect", text)
        self.assertIn("もう一度実行", text)
        self.assertEqual("", draft_left_message([]))

    def test_an_undecided_sign_in_is_a_question_and_a_decided_one_is_typed_on_the_store(self):
        undecided = draft_left(["review_signin"], True)[0]
        decided = draft_left(["review_signin"], False)[0]
        self.assertIn("残りの質問", undecided["how"])
        self.assertIn("App Store Connect", decided["how"])
        self.assertEqual("review_signin", undecided["item"])

    def test_a_partial_draft_in_the_ledger_is_read_into_the_state(self):
        with workspace() as (_, db):
            target = {"platform": "ios", "bundle": "org.example.fixture", "locales": ["ja"], "build_method": "ci", "store_id": "42"}
            profile = {"id": "fixture", "name": "Fixture", "repo": str(ROOT), "targets": {"ios": target}}
            release = {"id": "fixture/ios/1.0.12/108/production", "app": "fixture", "platform": "ios", "version": "1.0.12",
                       "build": "108", "track": "production", "regions": ["JP"]}
            save_config(db, "profiles", profile)
            save_config(db, "releases", release)
            state, keys = snapshot(db, profile, release)
            self.assertNotIn("listing_left", state["draft_settings"])
            digest = listing_draft_digest(target, keys, state.get("images", []))
            save_operation(db, release, "listing-draft", digest, "partial",
                           {"skipped": ["review_contact", "review_notes"], "required": ["review_contact", "export_compliance"]})
            state, _ = snapshot(db, profile, release)
            self.assertEqual(["review_contact"], [row["item"] for row in state["draft_settings"]["listing_left"]])
            self.assertFalse(state["draft_settings"]["listing_verified"])
            # Once a later draft read everything back, nothing is left to say.
            save_operation(db, release, "listing-draft", digest, "verified", {})
            state, _ = snapshot(db, profile, release)
            self.assertNotIn("listing_left", state["draft_settings"])
            self.assertTrue(state["draft_settings"]["listing_verified"])


class DraftStepTests(unittest.TestCase):
    release = {"id": "app/ios/1.0.0/1/production", "app": "app", "platform": "ios", "track": "production", "version": "1.0.0",
               "build": "1"}

    def steps(self, **settings):
        state = {"intake": {"saved_at": None}, "checks": [{"name": "metadata", "state": "pass"}, {"name": "screenshots", "state": "pass"}],
                 "draft_settings": {"api_ready": True, "upload_ready": True, "listing_verified": False, **settings}}
        return draft_steps(self.release, state, {"state": "PREPARE_FOR_SUBMISSION", "build": "1"}, "production")

    def test_the_step_that_comes_back_says_what_is_missing_and_stays_runnable(self):
        left = draft_left(["review_contact"])
        (step,) = self.steps(listing_left=left)
        self.assertEqual(("apple_draft", "ai", "ready", ["draft", self.release["id"]]),
                         (step["code"], step["owner"], step["state"], step["command"]))
        self.assertIn("審査の連絡先", step["reason"])
        self.assertIn("一部だけ", step["reason"])
        self.assertIn("App Store Connect", step["resume_when"])
        self.assertIn("もう一度実行", step["resume_when"])
        self.assertEqual(left, step["left_out"])

    def test_a_draft_that_was_never_tried_keeps_its_words(self):
        (step,) = self.steps()
        self.assertEqual("Appleの掲載下書きを保存して確かめる", step["title"])
        self.assertNotIn("left_out", step)

    def test_go_lists_it_with_the_person_and_keeps_the_command_that_reads_again(self):
        (step,) = self.steps(listing_left=draft_left(["review_contact"]))
        self.assertEqual("person", autopilot.who(step, {}))
        left = autopilot.handoff([(self.release, {}, [step])])
        (entry,) = left["person"]
        self.assertEqual([], left["agent"])
        self.assertIn("App Store Connect", entry["do"])
        self.assertEqual(["draft " + self.release["id"]], entry["commands"])
        (plain,) = self.steps()
        self.assertEqual("agent", autopilot.who(plain, {}))


class DraftAnswerTests(unittest.TestCase):
    def draft(self, review):
        with workspace() as (folder, db):
            profile = {"id": "fixture", "targets": {"ios": {"bundle": "org.example.app", "platform": "ios", "locales": ["ja"]}}}
            release = {"id": "release", "app": "fixture", "platform": "ios", "track": "production",
                       "metadata": str(folder), "version": "1.0.0", "build": "1"}
            save_config(db, "profiles", profile)
            save_config(db, "releases", release)
            with patch("launchtower.snapshot", return_value=({"checks": [], "images": []}, {"metadata": "m"})), \
                 patch("launchtower.require_ready"), patch("stores.Apple") as store, \
                 patch("launchtower.sync_apple_info", return_value={}), patch("launchtower.sync_apple_terms", return_value={}), \
                 patch("launchtower.sync_apple_pack", return_value={"skipped": [{"item": "review_notes", "reason": "x"}]}), \
                 patch("launchtower.sync_apple_review", return_value=review):
                store.return_value.sync_draft.return_value = {"state": "draft_verified"}
                return execute(folder, db, argparse.Namespace(command="draft", id="release"))

    def test_a_partial_draft_answers_with_the_items_and_the_way_in_plain_words(self):
        reason = "LAUNCHTOWER_REVIEW_CONTACT_EMAIL を認証ランナー経由で環境変数に渡してください。"
        result = self.draft({"skipped": [{"item": "review_contact", "reason": reason}]})
        self.assertEqual("draft_verified", result["state"])  # The shape other callers read is kept.
        self.assertEqual(["review_contact"], [row["item"] for row in result["left_out"]])
        self.assertIn("一部だけ保存しました", result["message"])
        self.assertIn("審査の連絡先", result["message"])
        self.assertIn("審査メモ", result["message"])  # Named as not sent, beside what keeps the draft open.
        self.assertIn("審査には出していません", result["message"])
        self.assertNotIn("LAUNCHTOWER_", result["message"])
        self.assertNotIn("LAUNCHTOWER_", json.dumps(result["left_out"], ensure_ascii=False))

    def test_a_whole_draft_says_it_was_read_back_and_not_submitted(self):
        result = self.draft({"review_contact": "already_in_store"})
        self.assertNotIn("left_out", result)
        self.assertIn("読み戻して確かめました", result["message"])
        self.assertIn("審査には出していません", result["message"])

    def test_a_state_without_a_sentence_gets_none(self):
        self.assertEqual("", store_result_message("draft", "something_new"))
        self.assertIn("審査への提出はしていません", store_result_message("review-draft", "verified"))
        self.assertIn("審査には出していません", store_result_message("upload-build", "processing"))


class RefusalTests(unittest.TestCase):
    def test_a_refusal_names_the_checks_to_finish_first(self):
        from launchtower import Blocked, require_ready
        state = {"checks": [{"name": "source", "state": "stale"}, {"name": "declarations", "state": "blocked"},
                            {"name": "qa", "state": "pending", "category": "additional_qa"},
                            {"name": "publication", "state": "pending"}, {"name": "metadata", "state": "pass"}]}
        with self.assertRaises(Blocked) as refused:
            require_ready(state, ("publication",))
        text = str(refused.exception)
        self.assertTrue(text.startswith("対象版の必須項目が残っています。"))
        self.assertIn("ソース監査", text)
        self.assertIn("確定した申告", text)
        for absent in ("登録済みQA", "公開確認", "掲載原稿", "source", "declarations"):
            self.assertNotIn(absent, text)
        self.assertIs(state, refused.exception.result)
        require_ready({"checks": [{"name": "metadata", "state": "pass"}]})


class WithdrawApprovalTests(unittest.TestCase):
    def setUp(self):
        simulated_owner(self)

    release = {"id": "fixture", "build": "1", "regions": ["JP"], "publication": "automatic"}

    def state(self):
        state = {key: "fixture" for key in ("app", "platform", "bundle", "store_id", "version", "build", "track")}
        state.update(checks=[], images=[])
        return state

    def test_a_withdrawn_approval_is_not_used_and_nothing_is_sent(self):
        with workspace() as (_, db):
            save_config(db, "releases", self.release)
            adapter, state = MockStore(), self.state()
            plan = dispatch_store(db, self.release, "submit", adapter, state, {})
            saved = dispatch_store(db, self.release, "submit", adapter, state, {}, plan["confirmation"], save_approval=True)
            self.assertEqual("approval_saved", saved["state"])
            self.assertIn("まだ審査には提出していません", saved["message"])
            self.assertIn("取り消せます", saved["message"])
            result = withdraw_approval(db, self.release, "submit")
            self.assertEqual(("approval_withdrawn", 1), (result["state"], result["withdrawn"]))
            self.assertIn("ストアには何も送っていません", result["message"])
            asked = dispatch_store(db, self.release, "submit", adapter, state, {}, use_approval=True)
            self.assertEqual("confirmation_required", asked["state"])
            self.assertEqual(0, adapter.calls)
            # The row stays readable, and what was approved is still in it.
            (row,) = history(db, self.release, "authorization-submit")
            self.assertEqual("withdrawn", row["state"])
            self.assertIn("withdrawn_at", json.loads(row["data"]))
            self.assertIn("approved", json.loads(row["data"]))

    def test_an_older_approval_left_in_the_ledger_is_withdrawn_with_the_newest(self):
        with workspace() as (_, db):
            save_config(db, "releases", self.release)
            adapter, state = MockStore(), self.state()
            first = dispatch_store(db, self.release, "submit", adapter, state, {})
            dispatch_store(db, self.release, "submit", adapter, state, {}, first["confirmation"], save_approval=True)
            wider = {**self.release, "regions": ["JP", "US"]}
            second = dispatch_store(db, wider, "submit", adapter, state, {})
            self.assertNotEqual(first["confirmation"], second["confirmation"])
            dispatch_store(db, wider, "submit", adapter, state, {}, second["confirmation"], save_approval=True)
            self.assertEqual(2, withdraw_approval(db, self.release, "submit")["withdrawn"])
            self.assertEqual([], saved_approvals(db, self.release, "submit"))
            for version in (self.release, wider):
                self.assertEqual("confirmation_required",
                                 dispatch_store(db, version, "submit", adapter, state, {}, use_approval=True)["state"])
            self.assertEqual(0, adapter.calls)

    def test_one_action_is_withdrawn_without_the_other_and_can_be_approved_again(self):
        with workspace() as (_, db):
            save_config(db, "releases", self.release)
            adapter, state = MockStore(), self.state()
            for action in ("submit", "publish"):
                plan = dispatch_store(db, self.release, action, adapter, state, {})
                dispatch_store(db, self.release, action, adapter, state, {}, plan["confirmation"], save_approval=True)
            withdraw_approval(db, self.release, "publish")
            self.assertEqual(1, len(saved_approvals(db, self.release, "submit")))
            self.assertEqual("no_saved_approval", withdraw_approval(db, self.release, "publish")["state"])
            plan = dispatch_store(db, self.release, "publish", adapter, state, {})
            dispatch_store(db, self.release, "publish", adapter, state, {}, plan["confirmation"], save_approval=True)
            self.assertEqual(1, len(saved_approvals(db, self.release, "publish")))
            # The approval that was not withdrawn is still used.
            self.assertIn(dispatch_store(db, self.release, "submit", adapter, state, {}, use_approval=True)["state"],
                          ("requested", "received"))
            self.assertEqual(1, adapter.calls)

    def test_the_command_touches_no_store(self):
        with workspace() as (folder, db):
            save_config(db, "profiles", {"id": "fixture", "targets": {"ios": {"bundle": "org.example.app", "platform": "ios", "locales": ["ja"]}}})
            release = {"id": "release", "app": "fixture", "platform": "ios", "track": "production", "version": "1.0.0", "build": "1"}
            save_config(db, "releases", release)
            save_operation(db, release, "authorization-submit", "digest", "approved", {"sections": [], "approved": {}})
            with patch("stores.Apple") as store, patch("launchtower.snapshot") as read:
                result = execute(folder, db, argparse.Namespace(command="submit", id="release", withdraw_approval=True,
                                                                approve=None, save_approval=None, use_approval=False))
                store.assert_not_called()
                read.assert_not_called()
            self.assertEqual("approval_withdrawn", result["state"])
            self.assertEqual([], saved_approvals(db, release, "submit"))
            self.assertNotIn("standing_held", result)
            self.assertNotIn("事前承認", result["message"])
            # R6-04: 事前承認が有効なアプリでは、取り消したバージョンに事前承認が使われないことと、事前承認のやめ方を言う。
            from submission import standing_approval
            target = {"platform": "ios", "bundle": "org.example.app", "store_id": "123"}
            terms = {**release, "publication": "manual", "price": "free", "regions": ["JP"], "purchases": False}
            shown = standing_approval(db, target, terms)
            standing_approval(db, target, terms, grant=shown["confirmation"])
            save_operation(db, release, "authorization-submit", "digest", "approved", {"sections": [], "approved": {}})
            for command, held in (("publish", False), ("submit", True)):
                save_operation(db, release, "authorization-" + command, "digest", "approved", {"sections": [], "approved": {}})
                result = execute(folder, db, argparse.Namespace(command=command, id="release", withdraw_approval=True,
                                                                approve=None, save_approval=None, use_approval=False))
                self.assertEqual(("approval_withdrawn", held), (result["state"], result.get("standing_held", False)))
                self.assertEqual(held, "このバージョンは、承認し直すか事前承認を与え直すまで" in result["message"])
                self.assertEqual(held, "--revoke" in result["message"])


if __name__ == "__main__":
    unittest.main()
