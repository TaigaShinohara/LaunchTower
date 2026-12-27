import unittest
from workflow import qa_coverage, test_record_progress as progress


class Coverage(unittest.TestCase):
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
