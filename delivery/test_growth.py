"""What a view costs must not follow how much the ledger has collected.

The work is counted, not timed: SQLite reports every 100 steps of its virtual machine, so the numbers are the same on a
slow and a fast machine."""
import json
import random
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import launchtower
from launchtower import database, encoded, execute, readback_scope, save_config, saved_readbacks

IOS = {"platform": "ios", "bundle": "org.example.grow", "locales": ["ja"], "build_method": "ci"}
ANDROID = {**IOS, "platform": "android"}


def release_of(platform, track, version="1.0", build="1"):
    return {"id": f"grow/{platform}/{version}/{build}/{track}", "app": "grow", "platform": platform, "version": version,
            "build": build, "track": track, "regions": ["JP"]}


def plain_readbacks(db, target, release):
    """The reading of `readbacks` before it used the indexes: the reference the fast one must agree with."""
    rows = [dict(row) for row in db.execute("SELECT * FROM readbacks WHERE scope=? ORDER BY id", (readback_scope(target),))]
    same = {json.loads(row["data"])["id"] for row in db.execute("SELECT data FROM releases")
            if all(json.loads(row["data"])[key] == release[key] for key in ("app", "platform", "version", "build"))}
    rows = [{**row, "fact": json.loads(row["data"])} for row in rows if row["release"] == release["id"]
            or row["kind"] in ("device", "running_app") and row["release"] in same]
    best, last, conflicts = {}, {}, {}
    for row in rows:
        key = (row["kind"], row["subject"])
        last[key] = row
        if row["fact"].get("outcome") not in (None, "unconfirmed"):
            best[key] = row
        if row["kind"] in ("device", "running_app") and row["fact"].get("outcome") in ("mismatch", "not_installed"):
            conflicts[row["subject"]] = {"id": row["id"], "observed_at": row["time"]}
    shown = {key: {"observed_at": row["time"], **row["fact"]} for key, row in {**last, **best}.items()}
    attempts = {}
    for (kind, subject), row in last.items():
        attempts.setdefault(kind, {})[subject] = {"observed_at": row["time"], **row["fact"]}
    return {"devices": {subject: value for (kind, subject), value in shown.items() if kind == "device"},
            "running_apps": {subject: value for (kind, subject), value in shown.items() if kind == "running_app"},
            "latest_attempts": attempts, "identity_conflicts": conflicts,
            "history": [{"id": row["id"], "kind": row["kind"], "subject": row["subject"], "observed_at": row["time"],
                         "release_id": row["release"], **row["fact"]} for row in rows[::-1][:20]]}


class GrowthTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.repo = self.folder / "repo"
        self.repo.mkdir()
        for argv in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-q", "--allow-empty", "-m", "t"]):
            subprocess.run(["git", "-C", str(self.repo), *argv], check=True, capture_output=True)
        context = database(self.folder / "workspace")
        self.db = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        self.profile("grow")
        self.releases = [release_of("ios", "production"), release_of("android", "production"), release_of("android", "internal")]
        for release in self.releases:
            save_config(self.db, "releases", release)

    def profile(self, app, repo=None):
        save_config(self.db, "profiles", {"id": app, "name": app, "repo": str(repo or self.repo),
                                          "targets": {"ios": IOS, "android": ANDROID}})

    def collect(self, first, last):
        """What repeated store checks, device checks, audits and captures leave behind."""
        with self.db:
            for release in self.releases:
                target = ANDROID if release["platform"] == "android" else IOS
                for n in range(first, last):
                    at = f"2026-01-01T00:00:00.{n:06d}+00:00"
                    for kind, subject in (("production_store", ""), ("test_store", ""), ("device", "phone"), ("running_app", "phone")):
                        self.db.execute("INSERT INTO readbacks(release,scope,kind,subject,data,time) VALUES (?,?,?,?,?,?)",
                                        (release["id"], readback_scope(target), kind, subject,
                                         encoded({"outcome": "observed", "source": "play_api", "state": "draft", "note": "x" * 200}), at))
                    self.db.execute("INSERT INTO operations VALUES (?,?,?,?,?,?)",
                                    (release["id"], "store-status", str(n), "observed", encoded({"state": "x" * 200}), at))
                    self.db.execute("INSERT INTO evidence VALUES (?,?,?,?,?,?)",
                                    (release["id"], "source", str(n), "pass", encoded({"message": "x" * 200}), at))
                    if n < 150:  # pictures a person took; their log has no index by time and is read by its keys
                        self.db.execute("INSERT INTO settings VALUES (?,?)",
                                        (f"screens:{release['id']}:{n:032d}", encoded({"event": str(n), "path": "x" * 100})))

    def cost(self, command, **values):
        import argparse
        steps = [0]

        def count():
            steps[0] += 1

        self.db.set_progress_handler(count, 100)
        try:
            shown = execute(self.folder / "workspace", self.db, argparse.Namespace(command=command, **values))
        finally:
            self.db.set_progress_handler(None, 0)
        return steps[0], len(encoded(shown))

    def test_a_long_history_does_not_make_the_views_heavier(self):
        self.collect(0, 150)
        views = (("list", {}), ("status", {"id": self.releases[1]["id"]}))
        few = [self.cost(name, **values) for name, values in views]
        self.collect(150, 3000)
        many = [self.cost(name, **values) for name, values in views]
        for (name, _), (steps, size), (more_steps, more_size) in zip(views, few, many):
            with self.subTest(view=name):
                self.assertLess(more_steps, steps * 1.2)  # twenty times the records
                self.assertLess(more_size, size * 1.1)

    def test_the_whole_history_is_still_there(self):
        self.collect(0, 150)
        release = self.releases[0]
        self.assertEqual(len(launchtower.capture_history(self.db, release)), 150)
        listed = launchtower.list_releases(self.db, self.folder / "workspace")["releases"]
        shown = next(item for item in listed if item["id"] == release["id"])
        self.assertEqual((len(shown["capture_history"]), shown["capture_history_total"]), (launchtower.VIEW_HISTORY, 150))
        self.assertEqual(shown["capture_history"][0]["event"], "149")
        self.assertEqual(len(shown["operations"]), launchtower.VIEW_OPERATIONS)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM operations WHERE release=?", (release["id"],)).fetchone()[0], 150)

    def test_the_work_grows_with_the_releases_and_not_with_their_square(self):
        def fill(first, last):
            for n in range(first, last):
                save_config(self.db, "releases", release_of("android", "production", version=f"2.{n}"))
            return self.cost("list")[0]

        small, large = fill(0, 20), fill(20, 200)
        self.assertLess(large, small * 200 / 20 * 1.3)

    def test_the_fast_reading_of_store_records_agrees_with_the_plain_one(self):
        chance = random.Random(20261224)
        subjects = {"production_store": ("",), "test_store": ("",), "participation": ("",), "device": ("a", "b", "c"),
                    "running_app": ("a", "c")}
        others = [release_of("android", "production", version="1.0.1"), release_of("android", "production", build="10")]
        for release in others:
            save_config(self.db, "releases", release)
        for round_ in range(30):
            with self.db:
                self.db.execute("DELETE FROM readbacks")
                for n in range(chance.randrange(60)):
                    release = chance.choice(self.releases + others)
                    kind = chance.choice(list(subjects))
                    fact = {"outcome": chance.choice(("observed", "unconfirmed", "mismatch", "not_installed")), "n": n,
                            "source": chance.choice(("console", "play_screen", "play_api"))}
                    if chance.random() < 0.1:
                        fact.pop("outcome")
                    self.db.execute("INSERT INTO readbacks(release,scope,kind,subject,data,time) VALUES (?,?,?,?,?,?)",
                                    (release["id"], readback_scope(ANDROID if release["platform"] == "android" else IOS), kind,
                                     chance.choice(subjects[kind]), encoded(fact), f"2026-01-01T00:00:{n:02d}+00:00"))
            for release in self.releases + others:
                target = ANDROID if release["platform"] == "android" else IOS
                expected, found = plain_readbacks(self.db, target, release), saved_readbacks(self.db, target, release)
                with self.subTest(round=round_, release=release["id"]):
                    self.assertEqual({key: found[key] for key in expected}, expected)

    def test_repositories_are_read_together_and_a_broken_one_once(self):
        import threading
        repos = []
        for n in range(4):
            repo = self.folder / f"repo{n}"
            repo.mkdir()
            repos.append(repo)
            self.profile(f"app{n}", repo)
            for track in ("production", "internal"):
                save_config(self.db, "releases", {**release_of("android", track), "id": f"app{n}/android/1.0/1/{track}", "app": f"app{n}"})
        together, seen = threading.Barrier(4, timeout=20), []

        def source(repo):
            if repo in repos:
                seen.append(repo)
                together.wait()  # raises unless all four are being read at the same time
                if repo == repos[0]:
                    raise ValueError("Git管理下のソースを確認してください。")
            return "digest"

        with patch.object(launchtower, "git_source", side_effect=source), \
                patch.object(launchtower, "declaration_source", return_value="digest"):
            listed = launchtower.list_releases(self.db, self.folder / "workspace")["releases"]
        self.assertEqual(sorted(seen), sorted(repos))
        messages = {item["id"]: item["next"] for item in listed}
        for track in ("production", "internal"):
            self.assertEqual(messages[f"app0/android/1.0/1/{track}"], "Git管理下のソースを確認してください。")


if __name__ == "__main__":
    unittest.main()
