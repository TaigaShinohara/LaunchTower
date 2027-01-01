#!/usr/bin/env python3
"""Run every test in delivery/, one process for each test file, several at the same time.

    python3 scripts/run-delivery-tests.py              one process per processor
    python3 scripts/run-delivery-tests.py --jobs 2

The number of tests that ran must equal the number `python3 -m unittest discover -s delivery` would run. A file that
stops early, or that is not picked up, fails the run.
"""
import argparse
import concurrent.futures
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAN = re.compile(r"^Ran (\d+) tests? in ", re.M)
# A test that compares the clock with a limit fails on a busy machine, so its file runs alone, at the end.
CLOCK = re.compile(r"assertLess\(time\.(?:monotonic|perf_counter|time)\(\)")
COUNT = "import sys, unittest; print(unittest.defaultTestLoader.discover(sys.argv[1]).countTestCases())"


def run(path, folder):
    began = time.monotonic()
    done = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(folder), "-p", path.name], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    return done.returncode, done.stdout.decode("utf-8", "replace"), time.monotonic() - began


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--folder", default=str(ROOT / "delivery"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    folder = Path(args.folder).resolve()
    wanted = subprocess.run([sys.executable, "-c", COUNT, str(folder)], cwd=ROOT, stdout=subprocess.PIPE, text=True)
    expected = int(wanted.stdout.split()[-1]) if wanted.returncode == 0 else -1
    # The largest files first, so that a long one does not begin when the others are done.
    files = sorted(folder.glob("test*.py"), key=lambda path: -path.stat().st_size)
    ran, failed = 0, []
    alone = [path for path in files if CLOCK.search(path.read_text(encoding="utf-8"))]
    with concurrent.futures.ThreadPoolExecutor(max(1, args.jobs)) as pool:
        going = {pool.submit(run, path, folder): path for path in files if path not in alone}

        def results():
            for future in concurrent.futures.as_completed(going):
                yield going[future].name, future.result()
            for path in alone:
                yield path.name, run(path, folder)

        for name, (code, out, took) in results():
            count = RAN.findall(out)
            ran += int(count[-1]) if count else 0
            # Python 3.12 and later end with 5 when a file holds no test. The total below still counts it.
            if code in (0, 5) and count:
                print(f"ok    {name}  {count[-1]} tests, {took:.0f}s", flush=True)
            else:
                failed.append(name)
                print(f"FAIL  {name}  exit {code}, {took:.0f}s\n{out}", flush=True)
    print(f"\ndelivery tests: {ran} ran of {expected}, {len(files)} files, {len(failed)} failed")
    for name in failed:
        print(f"FAIL  {name}")
    return 1 if failed or ran != expected or not ran else 0


if __name__ == "__main__":
    sys.exit(main())
