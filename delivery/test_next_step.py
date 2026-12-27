"""次の一手・現在地・発射台が、同じ状態について同じことを言うかを、合成した状態で確かめる（台帳もストアも使わない）。"""
import unittest

from storestate import STATE_WORDS, state_words
from workflow import REVIEW_APPROVED, REVIEW_REJECTED, REVIEW_WAIT, PUBLISHED, SUBMISSION_READY, workflows

CHECKS = ("screenshots", "artifact", "build_preflight", "conditions", "source", "metadata", "account", "declarations",
          "device", "checklist", "storefront")
STAGES = {name: [] for name in ("distribution", "participation", "availability", "installation", "qa")}


def checks(**changed):
    rows = [{"name": name, "state": changed.pop(name, "pass"), "message": name} for name in CHECKS]
    return rows + [{"name": name, "message": name, **value} for name, value in changed.items()]


def release(platform="ios", track="production", **extra):
    return {"id": f"app/{platform}/1.2/7/{track}", "app": "app", "platform": platform, "version": "1.2", "build": "7",
            "track": track, "first": True, "publication": "manual", **extra}


def state(rows, testing=False, **draft):
    result = {"checks": rows, "regions": ["JP"], "intake": {"saved_at": "t", "fields": []}, "store_states": [],
              "draft_settings": {"play_production": False, "play_staging": False, "managed_publishing": None,
                                 "play_edit_state": None, "api_ready": True, "upload_ready": True, **draft}}
    if testing:
        result["testing"] = {"stages": STAGES}
    return result


def seen(value, **extra):
    return {"production_store": {"outcome": "observed", "source": "api", "state": value, "observed_at": "t", **extra}}


def told(target, current, readbacks, phase="production"):
    result = workflows(target, current, readbacks)
    panel = result["journey"][phase]
    return ([item["code"] for item in result["phases"][phase]], panel["next"], result["flight"][phase]["state"], panel)


class BuildNotSentTest(unittest.TestCase):
    """ビルドをまだ送っていないだけの版は、止まっているとは言わない。別のビルドが紐づく読みだけがホールド。"""

    def test_apple_version_without_a_build_points_at_the_upload(self):
        for readbacks in (seen("registration_required"), seen("PREPARE_FOR_SUBMISSION", build=None)):
            codes, following, tower, panel = told(release(), state(checks(), listing_verified=True), readbacks)
            self.assertEqual(codes, ["store_build", "upload_build"])
            self.assertEqual((following["code"], following["state"], tower), ("upload_build", "ready", "preparing"))
            self.assertFalse([item for item in panel["stages"] if item["state"] == "attention" or item["attention"]])

    def test_without_an_api_key_the_step_says_how_to_send_the_build(self):
        _, following, tower, _ = told(release(), state(checks(), api_ready=False), seen("registration_required"))
        self.assertEqual((following["code"], following["state"], following["owner"], tower),
                         ("store_build", "waiting", "operator", "preparing"))
        self.assertIn("Transporter", following["resume_when"])
        self.assertIn("ビルド 7", following["reason"])

    def test_play_track_without_the_build_names_the_track(self):
        codes, following, tower, _ = told(release("android"), state(checks(), local_draft_prepared=True),
                                          seen("not_observed", other_builds=["6"]))
        self.assertEqual((codes, following["state"], tower), (["store_build"], "waiting", "preparing"))
        self.assertIn("Play Console", following["resume_when"])

    def test_another_build_on_the_version_still_holds(self):
        current = state(checks(), listing_verified=True)
        _, following, tower, _ = told(release(), current, seen("PREPARE_FOR_SUBMISSION", build="6"))
        self.assertEqual((following["code"], following["state"], tower), ("store_build", "blocked", "hold"))


class ApprovedWithOpenChecksTest(unittest.TestCase):
    """Apple の審査を通った版。古くなった自動の点検は承認の前に流し直し、通らない承認へ呼ばない。"""
    APPROVED = seen("PENDING_DEVELOPER_RELEASE", build="7")

    def test_stale_audit_runs_before_the_publish_approval(self):
        codes, following, tower, _ = told(release(), state(checks(source="stale")), self.APPROVED)
        self.assertEqual(codes, ["source"])
        self.assertEqual((following["code"], following["owner"], following["state"], tower),
                         ("source", "ai", "ready", "preparing"))
        self.assertIn("審査通過済み", following["reason"])
        self.assertEqual(following["command"][-1], "--prepare")

    def test_approval_returns_once_the_audit_passes(self):
        codes, following, tower, panel = told(release(), state(checks()), self.APPROVED)
        self.assertEqual((codes, following["code"], following["command"][-1], tower, panel["current"]),
                         (["approval"], "approval", "publish", "go", "publish"))
        self.assertEqual(following["reason"], "対象版と操作内容を本人が確認する段階です。")

    def test_approved_build_names_the_open_check_without_inviting_approval(self):
        for name, status in (("source", "pending"), ("declarations", "stale"), ("source", "blocked")):
            codes, following, tower, panel = told(release(), state(checks(**{name: status})), self.APPROVED)
            self.assertEqual((codes, following["code"], panel["current"]), ([name], name, "publish"))
            self.assertEqual(tower, "hold" if status == "blocked" else "preparing")
            self.assertEqual(following["before_publish"], 1)
            self.assertIn("公開前", following["reason"])

    def test_approved_work_stays_at_publication_and_uses_the_normal_priority(self):
        for other, expected in (("pending", "source"), ("stale", "source"), ("blocked", "account")):
            for platform, reading in (("ios", self.APPROVED), ("macos", self.APPROVED),
                                      ("android", seen("RELEASE_LIFECYCLE_STATE_APPROVED_NOT_PUBLISHED", versionCode="7"))):
                current = state(checks(source="stale", account=other), local_draft_prepared=True)
                codes, following, tower, panel = told(release(platform), current, reading)
                self.assertEqual((sorted(codes), following["code"], panel["current"]),
                                 (["account", "source"], expected, "publish"))
                self.assertEqual(codes[0], following["code"])
                self.assertEqual(following["before_publish"], 2)
                self.assertEqual(tower, "hold" if other == "blocked" else "preparing")
                if expected == "source":
                    self.assertEqual(following["command"][-1], "--prepare")
                else:
                    self.assertIn("at_store", following)
        codes, following, _, _ = told(release(), state(checks(source="stale", build_preflight="stale")), self.APPROVED)
        self.assertEqual((sorted(codes), following["owner"]), (["build_preflight", "source"], "ai"))

    def test_unanswered_intake_does_not_pull_an_approved_version_back(self):
        current = state(checks(source="stale"))
        current["intake"] = {"saved_at": None, "fields": []}
        codes, following, _, panel = told(release(), current, self.APPROVED)
        self.assertEqual((codes, following["code"], panel["current"]), (["source"], "source", "publish"))

    def test_only_required_checks_on_the_approved_build_count(self):
        optional = {"state": "pending", "category": "additional_qa"}
        current = state(checks(extra=optional))
        _, following, tower, _ = told(release(), current, self.APPROVED)
        self.assertEqual((following["code"], tower), ("approval", "go"))
        self.assertNotIn("before_publish", following)
        current = state(checks(account="blocked", extra=optional))
        for reading in (seen("PENDING_DEVELOPER_RELEASE", build="6"), seen("REJECTED", build="7")):
            _, following, tower, panel = told(release(), current, reading)
            self.assertNotIn("before_publish", following)
            self.assertNotEqual(panel["current"], "publish")
            self.assertNotEqual(tower, "go")
        _, following, _, _ = told(release(), current, self.APPROVED)
        self.assertEqual(following["before_publish"], 1)


class ManagedPublishingTest(unittest.TestCase):
    """公開の管理をオフと記録したら、記録を受け取ったことと、次にすることを言う。"""

    def step(self, managed):
        target = release("android", first=False)
        current = state(checks(), play_production=True, play_staging=True, managed_publishing=managed,
                        play_edit_state="validated")
        return told(target, current, seen("not_observed", other_builds=["6"]))[1]

    def test_off_is_told_apart_from_unread(self):
        unread, off = self.step(None), self.step(False)
        self.assertEqual((unread["code"], off["code"]), ("managed_publishing", "managed_publishing"))
        self.assertEqual((unread["owner"], off["owner"]), ("operator", "owner"))
        self.assertNotEqual((unread["title"], unread["reason"], unread["resume_when"]),
                            (off["title"], off["reason"], off["resume_when"]))
        self.assertIn("オフと記録されています", off["reason"])
        self.assertIn("自動で公開", off["reason"])
        self.assertIn("オンにし", off["resume_when"])
        self.assertEqual(off["at_store"], [{"code": "managed_publishing", "title": off["title"]}])

    def test_what_to_do_is_said_without_a_command_name(self):
        for managed in (None, False):
            task = self.step(managed)["resume_when"]
            for word in ("record-store-state", "managed_publishing", "Publishing overview"):
                self.assertNotIn(word, task)
            self.assertIn("公開の概要", task)
            self.assertIn("記録", task)

    def test_on_moves_to_the_approval(self):
        self.assertEqual(self.step(True)["code"], "approval")


class AppleDraftBeforeApprovalTest(unittest.TestCase):
    """掲載下書きの保存と審査用下書きへの追加（エージェントの一手）が残る間は、提出の承認より前に出す。"""
    READY = seen("PREPARE_FOR_SUBMISSION", build="7")

    def test_unsaved_listing_draft_comes_first(self):
        codes, following, tower, panel = told(release(), state(checks()), self.READY)
        self.assertEqual((codes, following["code"], tower, panel["current"]),
                         (["apple_draft", "approval"], "apple_draft", "preparing", "prepare"))

    def test_review_draft_comes_first(self):
        codes, following, tower, _ = told(release(), state(checks(), listing_verified=True), self.READY)
        self.assertEqual((codes, following["code"], tower), (["review_draft", "approval"], "review_draft", "preparing"))

    def test_a_draft_left_with_only_the_age_rating_does_not_hide_the_approval(self):
        # R4-01: 年齢制限の回答はストアから読み直せない。App Store Connectで直接答えた版で、承認が次の一手に出る。
        age = {"item": "age_rating", "title": "年齢制限の回答", "how": "書く。"}
        contact = {"item": "review_contact", "title": "審査の連絡先", "how": "入力する。"}
        codes, following, tower, _ = told(release(), state(checks(), listing_left=[age]), self.READY)
        self.assertEqual((codes, following["code"], following["command"][-1], tower),
                         (["approval", "apple_draft"], "approval", "submit", "go"))
        # ストアで入れれば読み直せる項目が残るときは、今までどおり下書きが先。
        for left in ([contact], [age, contact]):
            codes, following, _, _ = told(release(), state(checks(), listing_left=left), self.READY)
            self.assertEqual((codes, following["code"]), (["apple_draft", "approval"], "apple_draft"), left)

    def test_the_age_rating_says_the_way_that_clears_it(self):
        from submission import draft_left
        how = draft_left(["age_rating"])[0]["how"]
        self.assertIn("apple_declarations.json", how)
        self.assertIn("読み直せない", how)
        self.assertNotIn("直接答える。", how)

    def test_approval_leads_when_nothing_is_left_to_draft(self):
        cases = ((state(checks(), listing_verified=True, review_verified=True), self.READY),
                 (state(checks(), api_ready=False), self.READY),
                 (state(checks(), listing_verified=True), seen("READY_FOR_REVIEW", build="7")),
                 (state(checks()), {"production_store": {**self.READY["production_store"], "source": "console"}}))
        for current, readbacks in cases:
            codes, following, tower, panel = told(release(), current, readbacks)
            self.assertEqual((codes, following["code"], following["command"][-1], tower, panel["current"]),
                             (["approval"], "approval", "submit", "go", "review"))
            self.assertTrue(following["review_summary"])


class TesterDecisionTest(unittest.TestCase):
    """テスト用トラックの版では、テスターの未定が次の一手になる。製品版では進行を止めない。"""

    def test_undecided_plan_is_the_next_step_and_a_hold(self):
        for platform in ("ios", "android"):
            rows = checks(testers={"state": "blocked"})
            _, following, tower, panel = told(release(platform, "closed"), state(rows, True), {}, "test")
            self.assertEqual((following["code"], following["owner"], following["state"], tower),
                             ("testers", "owner", "blocked", "hold"), platform)
            self.assertEqual(next(item["state"] for item in panel["stages"] if item["key"] == panel["current"]), "attention")

    def test_addresses_not_ready_is_asked_without_a_hold(self):
        rows = checks(testers={"state": "pending"})
        _, following, tower, _ = told(release("ios", "closed"), state(rows, True), {}, "test")
        self.assertEqual((following["code"], following["owner"], following["state"], tower),
                         ("testers", "owner", "waiting", "preparing"))

    def test_production_version_is_not_asked_in_its_test_phase(self):
        rows = checks(testers={"state": "blocked", "category": "decision"})
        _, following, _, _ = told(release(), state(rows, True), {}, "test")
        self.assertNotEqual(following["code"], "testers")


class HoldAgreementTest(unittest.TestCase):
    """本番でも、発射台のホールドは現在地が選んだ一手が止まっているときだけ（点検の並び順で変わらない）。"""

    def assert_agree(self, **changed):
        _, following, tower, panel = told(release(), state(checks(**changed)), {})
        here = next(item["state"] for item in panel["stages"] if item["key"] == panel["current"])
        self.assertEqual(tower == "hold", here == "attention", (changed, following["code"], tower))
        return following["code"], tower

    def test_blocked_audit_holds_whatever_comes_first_in_the_list(self):
        self.assertEqual(self.assert_agree(source="blocked"), ("source", "hold"))
        self.assertEqual(self.assert_agree(screenshots="pending", source="blocked"), ("source", "hold"))
        self.assertEqual(self.assert_agree(artifact="pending", metadata="blocked"), ("metadata", "hold"))

    def test_earlier_unconfirmed_step_is_not_a_hold(self):
        self.assertEqual(self.assert_agree(account="pending", source="blocked"), ("account", "preparing"))
        self.assertEqual(self.assert_agree(account="pending", screenshots="blocked"), ("account", "preparing"))


class StateWordsTest(unittest.TestCase):
    def test_every_state_the_workflow_knows_has_words(self):
        for value in sorted(REVIEW_WAIT | REVIEW_APPROVED | REVIEW_REJECTED | SUBMISSION_READY | PUBLISHED):
            self.assertIn(value, STATE_WORDS)
            self.assertNotRegex(state_words(value), "[A-Z_]{4,}")

    def test_unknown_state_keeps_its_name_in_brackets(self):
        self.assertEqual(state_words("SOMETHING_NEW"), "ほかの状態（SOMETHING_NEW）")
        self.assertNotIn("None", state_words(None))

    def test_reasons_do_not_carry_the_constant(self):
        waiting = told(release(), state(checks()), seen("IN_REVIEW", build="7"))[1]
        self.assertEqual((waiting["code"], waiting["reason"]), ("review", "最新のストア状態は「審査中」です。"))
        other = told(release(), state(checks()), seen("REPLACED_WITH_NEW_VERSION", build="7"))[1]
        self.assertEqual((other["code"], other["reason"]),
                         ("store_state", "最新のストア状態は「ほかの状態（REPLACED_WITH_NEW_VERSION）」です。"))
        play = told(release("android", "internal"), state(checks(), True, local_draft_prepared=True),
                    {"test_store": {"outcome": "observed", "source": "play_api", "state": "RELEASE_LIFECYCLE_STATE_DRAFT",
                                    "versionCode": "7", "observed_at": "t"}}, "test")[1]
        self.assertEqual(play["code"], "distribution")
        self.assertIn("（下書き）", play["reason"])


if __name__ == "__main__":
    unittest.main()
