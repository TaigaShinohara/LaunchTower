#!/usr/bin/env python3
"""Tests .github/scripts/plan-checks.py and retry-unstarted.py. It asks GitHub nothing."""
import importlib.util
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / f".github/scripts/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


plan_checks = load("plan-checks")
retry = load("retry-unstarted")
ALL = {"guard": True, "app": True}
NONE = {"guard": False, "app": False}


def passed(_repository, head):
    return [{"head_sha": head, "conclusion": "success"}]


def nothing(_repository, _head):
    return []


class Needs(unittest.TestCase):
    def test_app_and_engine_changes_skip_the_guard_only(self):
        for path in ("delivery/flight.py", "desktop/Sources/A.swift", "CHANGELOG.md", "agent-os/guides/REGISTER.md", "AGENTS.md"):
            self.assertFalse(plan_checks.needs([path])["guard"], path)
        self.assertTrue(plan_checks.needs(["delivery/flight.py"])["app"])

    def test_anything_the_guard_may_read_runs_it(self):
        for path in ("agent-os/hooks/launchtower-guard.sh", "data/x.json", "scripts/install.sh", "docs/APPLE.md", "VERSION",
                     ".github/workflows/ci.yml", "new-folder/x", "x/delivery/y", "deliveryx/y"):
            self.assertEqual(plan_checks.needs(["delivery/a.py", path]), ALL, path)

    def test_only_text_for_github_skips_the_app(self):
        self.assertEqual(plan_checks.needs(["CHANGELOG.md"]), NONE)
        self.assertTrue(plan_checks.needs([".github/scripts/plan-checks.py"])["app"])
        self.assertTrue(plan_checks.needs(["docs/APPLE.md"])["app"])

    def test_no_path_runs_everything(self):
        self.assertEqual(plan_checks.needs([]), ALL)

    def test_the_workflow_deletes_every_path_that_skips_the_guard(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        removals = re.findall(r"run: rm -rf (.+)", workflow)
        # guard, installer and macos-guard.
        self.assertEqual(len(removals), 3)
        for line in removals:
            self.assertEqual(set(line.split()), {"delivery", "desktop", "assets", "evals", "agent-os/guides", "AGENTS.md", "CHANGELOG*.md"})
        for path in ("delivery/x", "desktop/x", "assets/x", "evals/x", "agent-os/guides/x", "AGENTS.md", "CHANGELOG-2.md"):
            self.assertRegex(path, plan_checks.UNRELATED_TO_GUARD)


class Plan(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        self.git("init", "-q", "-b", "main")
        self.first = self.commit("data/a.json", "1")
        self.git("checkout", "-q", "-b", "topic")
        self.head = self.commit("delivery/a.py", "1")
        self.git("checkout", "-q", "main")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=Dev", "-c", "user.email=dev@example.com", *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, path, text):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", path)
        return self.git("rev-parse", "HEAD")

    def merge(self):
        self.git("merge", "-q", "--no-ff", "-m", "merge", "topic")

    def plan(self, event, runs, before=None):
        return plan_checks.plan(event, before or self.first, "o/r", runs)[0]

    def test_a_pull_request_is_judged_by_its_own_files(self):
        self.commit("data/b.json", "main moved on")
        self.merge()
        self.assertEqual(self.plan("pull_request", nothing), {"guard": False, "app": True})

    def test_a_merge_of_the_files_that_passed_is_not_tested_again(self):
        self.merge()
        self.assertEqual(self.plan("push", passed), NONE)

    def test_a_merge_whose_pull_request_did_not_pass_is_tested(self):
        self.merge()
        self.assertEqual(self.plan("push", nothing), {"guard": False, "app": True})

    def test_a_merge_that_mixes_in_newer_work_is_tested(self):
        before = self.commit("data/b.json", "main moved on")
        self.merge()
        self.assertEqual(self.plan("push", passed, before), {"guard": False, "app": True})

    def test_a_plain_push_is_tested(self):
        self.commit("data/b.json", "1")
        self.assertEqual(self.plan("push", passed), ALL)

    def test_an_unknown_start_or_event_runs_everything(self):
        self.commit("delivery/b.py", "1")
        self.assertEqual(self.plan("push", passed, "0" * 40), ALL)
        self.assertEqual(self.plan("schedule", passed), ALL)
        self.assertEqual(self.plan("workflow_dispatch", passed), ALL)

    def test_a_commit_that_cannot_be_read_runs_everything(self):
        script = ROOT / ".github/scripts/plan-checks.py"
        self.commit("delivery/b.py", "1")
        done = subprocess.run(["python3", str(script)], capture_output=True, text=True, check=True,
                              env=dict(os.environ, EVENT="push", BEFORE="1" * 40, GITHUB_REPOSITORY="o/r"))
        self.assertEqual(done.stdout, "guard=true\napp=true\n")


class Retry(unittest.TestCase):
    PASSED = {"name": "validate", "conclusion": "success", "steps": [{}]}
    SKIPPED = {"name": "guard", "conclusion": "skipped", "steps": []}
    UNSTARTED = {"name": "macos", "conclusion": "cancelled", "steps": []}
    FAILED = {"name": "guard", "conclusion": "failure", "steps": [{}]}
    STOPPED = {"name": "guard", "conclusion": "cancelled", "steps": [{}]}

    def decide(self, *jobs, newest=7, **run):
        return retry.decide({"id": 7, "event": "pull_request", "conclusion": "failure", "run_attempt": 1, **run}, jobs, newest)[0]

    def test_only_jobs_that_never_began_are_tried_again(self):
        self.assertTrue(self.decide(self.PASSED, self.SKIPPED, self.UNSTARTED))
        self.assertFalse(self.decide(self.PASSED, self.UNSTARTED, self.FAILED))
        self.assertFalse(self.decide(self.UNSTARTED, self.STOPPED))
        self.assertFalse(self.decide(self.PASSED))

    def test_it_stops_after_a_few_attempts_and_leaves_a_stopped_run_alone(self):
        self.assertFalse(self.decide(self.UNSTARTED, run_attempt=4))
        self.assertFalse(self.decide(self.UNSTARTED, conclusion="cancelled"))

    def test_an_older_run_does_not_stop_a_newer_one(self):
        self.assertFalse(self.decide(self.UNSTARTED, newest=8))
        self.assertTrue(self.decide(self.UNSTARTED, newest=8, event="push"))


if __name__ == "__main__":
    unittest.main()
