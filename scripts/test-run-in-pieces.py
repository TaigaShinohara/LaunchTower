#!/usr/bin/env python3
"""Tests that run-guard-tests.py and run-delivery-tests.py leave no test out and report every failure."""
import contextlib
import importlib.util
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("run_guard_tests", HERE / "run-guard-tests.py")
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)

HEAD = """#!/usr/bin/env bash
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PASS=0; FAIL=0
GUARD_TEST_WORKSPACE="$(mktemp -d)"
ok() { PASS=$((PASS+1)); printf 'PASS  %s\\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf 'FAIL  %s\\n' "$1"; }
"""
FOOT = """rm -rf "$GUARD_TEST_WORKSPACE"
echo "launchtower-guard-test: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
"""


class GuardPieces(unittest.TestCase):
    def suite(self, body):
        return guard.Suite(HEAD + body + FOOT, "/tmp")

    def starts(self, body):
        suite = self.suite(body)
        return [suite.body[cut].code.split("\n")[0] for cut in suite.cuts]

    def run_main(self, body, *args):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "suite.sh"
            path.write_text(HEAD + body + FOOT)
            out = io.StringIO()
            with mock.patch.object(guard, "SUITE", path), mock.patch.object(sys, "argv", ["x", "--size", "1", *args]), \
                    contextlib.redirect_stdout(out):
                code = guard.main()
        return code, out.getvalue()

    def test_the_real_suite_is_covered_once_by_any_number_of_machines(self):
        suite = guard.Suite(guard.SUITE.read_text(encoding="utf-8"), guard.SUITE.parent)
        pieces = suite.pieces(120)
        self.assertGreater(len(pieces), 30)
        for total in (1, 2, 3):
            seen = [s for shard in range(total) for i, p in enumerate(pieces) if i % total == shard for s in range(*p)]
            self.assertEqual(sorted(seen), list(range(len(suite.body))))
        text = guard.SUITE.read_text(encoding="utf-8")
        whole = "\n".join([s.text for s in suite.all])
        self.assertEqual(whole.rstrip("\n"), text.rstrip("\n"))

    def test_no_cut_where_a_later_line_needs_an_earlier_value(self):
        self.assertEqual(self.starts('D="$(mktemp -d)"\n[ -d "$D" ] && ok a || bad a\nD="$(mktemp -d)"\nrm -rf "$D"\n'),
                         ['D="$(mktemp -d)"', 'D="$(mktemp -d)"'])

    def test_a_value_used_through_a_function_counts(self):
        self.assertEqual(self.starts('D="$(mktemp -d)"\nsee() { ls "$D"; }\nsee && ok a || bad a\nok b\n'),
                         ['D="$(mktemp -d)"', "ok b"])

    def test_a_value_set_for_one_command_does_not_last(self):
        self.assertEqual(self.starts('D="$(mktemp -d)"\nD="$HERE" true\nls "$D"\nok a\n'), ['D="$(mktemp -d)"', "ok a"])

    def test_a_name_in_single_quotes_or_a_comment_is_not_a_use(self):
        self.assertEqual(self.starts("D=\"$(mktemp -d)\"\nok 'no $D' # $D\n"), ['D="$(mktemp -d)"', "ok 'no $D' # $D"])

    def test_an_exported_name_holds_the_piece_together(self):
        self.assertEqual(self.starts("export A=1\nok a\nunset A\nok b\n"), ["export A=1", "ok b"])

    def test_constants_functions_and_every_case_reach_the_pieces(self):
        body = "K=5\nten() { echo 10; }\n" + "".join(
            f'V="$(ten)"; [ "$V" -eq 10 ] && [ "$K" -eq 5 ] && ok "case {i}" || bad "case {i}"\n' for i in range(9))
        both = ""
        for shard in ("1/2", "2/2"):
            code, out = self.run_main(body, "--shard", shard)
            self.assertEqual(code, 0, out)
            both += out
        for i in range(9):
            self.assertEqual(both.count(f"PASS  case {i}\n"), 1)

    def test_a_failed_case_and_a_piece_that_stops_early_fail_the_run(self):
        self.assertEqual(self.run_main("ok a\nbad b\n")[0], 1)
        self.assertEqual(self.run_main("ok a\nexit 0\nok b\n")[0], 1)
        code, out = self.run_main('ok a\n[ "$NEVER_SET" ] || ok b\nok c\n')
        self.assertEqual(code, 1)
        self.assertIn("NEVER_SET: unbound variable", out)

    def test_a_name_in_arithmetic_is_a_use(self):
        self.assertEqual(self.starts("T0=$SECONDS\nok a\n[ $((SECONDS-T0)) -lt 9 ] && ok b\nok c\n"), ["T0=$SECONDS", "ok c"])

    def test_the_sample_apps_do_not_sit_in_a_folder_named_like_tests(self):
        code, out = self.run_main('D="$(mktemp -d)"; case "$D" in *[Tt]est*|*guard*) bad "$D" ;; *) ok a ;; esac\n')
        self.assertEqual(code, 0, out)


class DeliveryFiles(unittest.TestCase):
    def run_files(self, **files):
        with tempfile.TemporaryDirectory() as folder:
            for name, text in files.items():
                (Path(folder) / f"{name}.py").write_text("import unittest\nclass T(unittest.TestCase):\n" + text)
            return subprocess.run([sys.executable, str(HERE / "run-delivery-tests.py"), "--folder", folder],
                                  capture_output=True, text=True)

    def test_every_file_runs(self):
        done = self.run_files(test_a="    def test_a(self): pass\n", test_b="    def test_b(self): pass\n")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("2 ran of 2, 2 files, 0 failed", done.stdout)

    def test_a_file_that_measures_time_runs_after_the_others(self):
        clock = "    def test_a(self):\n        import time\n        self.assertLess(time.monotonic() - time.monotonic(), 5)\n"
        done = self.run_files(test_a=clock, test_b="    def test_b(self):\n        import time; time.sleep(1)\n")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertLess(done.stdout.index("test_b.py"), done.stdout.index("test_a.py"))

    def test_a_failure_and_an_early_end_fail_the_run(self):
        good = "    def test_a(self): pass\n"
        self.assertEqual(self.run_files(test_a=good, test_b="    def test_b(self): self.fail()\n").returncode, 1)
        self.assertEqual(self.run_files(test_a=good, test_b="    def test_b(self):\n        import os; os._exit(0)\n").returncode, 1)


if __name__ == "__main__":
    unittest.main()
