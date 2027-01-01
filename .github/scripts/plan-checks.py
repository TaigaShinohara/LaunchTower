#!/usr/bin/env python3
"""Decide which of the long CI suites this change needs. Prints guard=true|false and app=true|false.

- The guard and installer suites read agent-os/hooks/, scripts/, data/, docs/ and references/. A change that only touches the
  Mac app, the delivery engine or the guides cannot alter their result. CI deletes UNRELATED_TO_GUARD before it runs them, so a test
  that starts to read one of those paths fails at once instead of being skipped.
- A merge into main whose files are exactly those of a pull request head that passed is not tested a second time.
- Anything else, and anything this script cannot work out, runs everything.
"""
import json
import os
import re
import subprocess
import sys

UNRELATED_TO_GUARD = re.compile(r"(?:delivery|desktop|assets|evals|agent-os/guides)/|AGENTS\.md$|CHANGELOG[^/]*\.md$")
# Text for people on GitHub. Neither the app nor any test reads it.
UNRELATED_TO_APP = re.compile(r"\.github/(?!workflows/|scripts/)|CHANGELOG[^/]*\.md$")


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def needs(paths):
    """What a list of changed paths needs. No path at all means the comparison went wrong, so everything."""
    paths = list(paths)
    return {
        "guard": not paths or any(not UNRELATED_TO_GUARD.match(path) for path in paths),
        "app": not paths or any(not UNRELATED_TO_APP.match(path) for path in paths),
    }


def changed(base):
    return [path for path in git("diff", "--name-only", "--no-renames", "-z", base, "HEAD").split("\0") if path]


def passed_runs(repository, head):
    """The finished, successful pull request runs of this workflow for a commit."""
    answer = subprocess.run(
        ["gh", "api", "-X", "GET", f"repos/{repository}/actions/workflows/ci.yml/runs", "-f", f"head_sha={head}",
         "-f", "event=pull_request", "-f", "status=success"], check=True, capture_output=True, text=True).stdout
    return [run for run in json.loads(answer)["workflow_runs"]
            if run["head_sha"] == head and run["conclusion"] == "success"]


def tested_head(repository, runs=passed_runs):
    """The pull request head this merge brings in, when it holds exactly the same files and has passed."""
    parents = git("rev-list", "--parents", "-n", "1", "HEAD").split()[1:]
    if len(parents) != 2 or git("rev-parse", "HEAD^{tree}") != git("rev-parse", f"{parents[1]}^{{tree}}"):
        return None
    return parents[1] if runs(repository, parents[1]) else None


def plan(event, before, repository, runs=passed_runs):
    everything = {"guard": True, "app": True}
    if event == "pull_request":
        # The checkout is the merge of main and the pull request, so its first parent is main.
        return needs(changed("HEAD^1")), "the files this pull request changes"
    if event == "push":
        head = tested_head(repository, runs)
        if head:
            return {"guard": False, "app": False}, f"the same files passed as pull request head {head[:12]}"
        if re.fullmatch(r"[0-9a-f]{40}", before or "") and before.strip("0"):
            return needs(changed(before)), f"the files changed since {before[:12]}"
    return everything, "a full run"


def main():
    try:
        wanted, why = plan(os.environ.get("EVENT"), os.environ.get("BEFORE"), os.environ.get("GITHUB_REPOSITORY"))
    except (subprocess.CalledProcessError, ValueError, KeyError, OSError) as error:
        wanted, why = {"guard": True, "app": True}, f"a full run, because the change could not be read ({error})"
    print(f"Decided from {why}", file=sys.stderr)
    for name, value in wanted.items():
        print(f"{name}={str(value).lower()}")


if __name__ == "__main__":
    main()
