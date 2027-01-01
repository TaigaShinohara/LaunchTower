#!/usr/bin/env python3
"""Ask GitHub again for the jobs of a CI run that never got a machine. Used by .github/workflows/retry-unstarted.yml.

GitHub cancels a job that waits about 15 minutes for a macOS machine, and the run then counts as failed although no test
failed. A run with any job that began and did not pass is left alone, so a failed test is never run a second time here.
"""
import json
import os
import subprocess

MOST_ATTEMPTS = 4


def decide(run, jobs, newest):
    """(whether to run the unstarted jobs again, why)"""
    if run["conclusion"] != "failure":
        return False, f"the run ended as {run['conclusion']}"
    if run["run_attempt"] >= MOST_ATTEMPTS:
        return False, f"it was tried {run['run_attempt']} times"
    if run["event"] == "pull_request" and newest != run["id"]:
        return False, "a newer run of this branch exists, and running this one again would stop it"
    unstarted = [job["name"] for job in jobs if job["conclusion"] == "cancelled" and not job["steps"]]
    ended_badly = [job["name"] for job in jobs if job["conclusion"] not in ("success", "skipped") and job["name"] not in unstarted]
    if ended_badly:
        return False, f"a job began and did not pass: {', '.join(ended_badly)}"
    if not unstarted:
        return False, "every job began"
    return True, f"no machine was found for {', '.join(unstarted)}"


def api(path, *args):
    done = subprocess.run(["gh", "api", path, *args], check=True, capture_output=True, text=True)
    return json.loads(done.stdout) if done.stdout.strip() else {}


def main():
    base = f"repos/{os.environ['GITHUB_REPOSITORY']}/actions"
    run = api(f"{base}/runs/{int(os.environ['RUN_ID'])}")
    jobs = api(f"{base}/runs/{run['id']}/jobs?per_page=100")["jobs"]
    newest = api(f"{base}/workflows/{run['workflow_id']}/runs", "-X", "GET", "-f", "event=pull_request", "-f", "per_page=1",
                 "-f", f"branch={run['head_branch']}")["workflow_runs"]
    again, why = decide(run, jobs, newest[0]["id"] if newest else None)
    print(f"{'Running again' if again else 'Not running again'}: {why}")
    if again:
        api(f"{base}/runs/{run['id']}/rerun-failed-jobs", "-X", "POST")


if __name__ == "__main__":
    main()
