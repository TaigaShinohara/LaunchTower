import unittest
from workflow import qa_coverage, test_record_progress as progress, test_steps as steps, workflows


class Coverage(unittest.TestCase):
    def test_records_are_scanned_by_stage_not_by_device(self):
        class Rows(list):
            scans = 0

            def __iter__(self):
                self.scans += 1
                return super().__iter__()

        devices = [f"phone-{i:03d}" for i in range(40)]
        stages = {"distribution": [{"outcome": "pass"}]}
        for name in ("participation", "availability", "installation", "qa"):
            stages[name] = Rows({"device": d, "outcome": "pass", "operation": "save", "version": "1", "build": "1"}
                                for d in reversed(devices))
        release = {"id": "sample/ios/1/1/production", "app": "sample", "platform": "ios", "version": "1", "build": "1",
                   "track": "production", "test_plan": {d: ["save"] for d in devices}}
        state = {"checks": [], "testing": {"stages": stages}, "regions": []}
        result = workflows(release, state, {})
        self.assertEqual(result["flight"]["test"]["state"], "hopped")
        self.assertEqual(stages["qa"].scans, 1)
        self.assertEqual(stages["participation"].scans, 1)
        # A new reading must see a failure even on a device with a previous deferral.
        stages["qa"][0]["outcome"] = "blocked"
        state["testing"]["qa_decisions"] = [{"device": devices[-1], "operation": "save"}]
        task = workflows(release, state, {})["phases"]["test"][0]
        self.assertEqual((task["device"], task["code"], task["state"]), (devices[-1], "qa", "blocked"))

    def test_plan_and_readback_use_their_own_device_sets(self):
        release = {"id": "sample/ios/1/1/production", "platform": "ios", "version": "1", "build": "1"}
        testing = {"stages": {"distribution": [{"outcome": "pass"}], "participation": [],
                              "availability": [], "installation": [], "qa": []}}
        readbacks = {"devices": {"b": {}}, "running_apps": {"a": {}}}
        self.assertEqual([t["device"] for t in steps(release, testing, readbacks)], ["a", "b"])
        self.assertEqual(progress(release, testing), [])
        release["test_plan"] = {"z": ["save"]}
        self.assertEqual([t["device"] for t in steps(release, testing, readbacks)], ["z"])
        self.assertEqual(progress(release, testing), ["pending"] * 4)

    def test_held_then_passed(self):
        plan = {"test_plan": {"phone": ["open", "save"]}}
        save = {"device": "phone", "operation": "save"}
        rows = [{"device": "phone", "operation": "open", "outcome": "pass"}]
        state = {"stages": {"qa": rows}, "qa_decisions": [save]}
        self.assertIn("計画なし", qa_coverage({}, state)["title"])
        self.assertEqual(["phone · save（保留）"], qa_coverage(plan, state)["remaining"])
        rows.append(dict(save, outcome="pass"))
        self.assertIn("合格 2/2・保留 0", qa_coverage(plan, state)["title"])
        self.assertFalse(qa_coverage(plan, state)["remaining"])

    def test_a_hold_never_counts_as_passing_a_device_stage(self):
        plan = {"test_plan": {"phone": ["save"], "tablet": ["open", "save"]}}
        held = [{"device": device, "operation": "save"} for device in plan["test_plan"]]
        rows = [{"device": "tablet", "operation": "open", "outcome": "pass"}]
        state = {"stages": {"qa": rows}, "qa_decisions": held}
        self.assertEqual(progress(plan, state)[-2:], ["pending", "pending"])
        result = qa_coverage(plan, state)
        self.assertEqual([result[key] for key in ("planned", "passed", "held", "open")], [3, 1, 2, 0])
        rows.extend([dict(held[0], outcome="pass"), dict(held[1], outcome="blocked")])
        self.assertEqual(progress(plan, state)[-2:], ["pass", "blocked"])
        rows[-1]["outcome"] = "pass"
        self.assertEqual(progress(plan, state)[-2:], ["pass", "pass"])
        self.assertEqual(qa_coverage(plan, state)["held"], 0)
