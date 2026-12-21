import unittest
from workflow import qa_coverage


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
