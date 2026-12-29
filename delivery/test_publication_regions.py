"""Publication coverage is a readback for a version, separate from its distribution policy."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import launchtower as tower
from stores import StoreError


class PublicationRegionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.db = self.stack.enter_context(tower.database(Path(temp.name)))
        self.release = dict(id="demo/ios/1.2/7/production", app="demo", platform="ios", version="1.2",
                            build="7", track="production", region_scope="worldwide", regions=[], region_excludes=["CN"])
        self.target = dict(platform="ios", store_id="123", bundle="example.timer")
        self.profile = {"targets": {"ios": self.target}}
        tower.save_config(self.db, "releases", self.release)
        self.stack.enter_context(patch.object(tower, "snapshot", return_value=({"checks": []}, {"publication": "key"})))
        self.apple = self.stack.enter_context(patch("stores.Apple")).return_value
        self.apple.status.return_value = {"state": "READY_FOR_DISTRIBUTION", "build": "7"}
        self.apple.is_published.return_value = True
        self.apple.configured_territories.return_value = ["JPN", "USA"]

    def proof(self):
        return tower.observe(self.db, self.release, "publication", "key", "")

    def verify(self):
        return tower.verify_publication(self.db, self.profile, self.release)

    def attest(self, code, status):
        args = argparse.Namespace(check="publication", checked_by="person", evidence="実機のストア", region=[code], note="端末で照合", outcome="pass", region_state=status)
        tower.attest(self.db, self.profile, self.release, args)

    def test_worldwide_partial_then_resume_without_changing_terms(self):
        self.apple.public_storefront.side_effect = [
            {"region": "JP", "version": "1.2", "state": "observed"}, StoreError("offline"),
            {"region": "US", "version": "1.2", "state": "observed"}]
        self.assertEqual("unconfirmed", self.verify()["state"])
        self.assertFalse(tower.published_record(self.db, self.release))
        plan = tower.publication_plan(self.db, self.target, self.release, {}, self.proof())
        self.assertEqual(["JP", "US"], plan["regions"])
        self.assertIsNone(plan["issue"])
        self.assertEqual("excluded", plan["countries"]["CN"]["state"])
        self.assertEqual("unavailable", plan["countries"]["US"]["state"])
        self.assertEqual("verified", self.verify()["state"])
        self.assertEqual(["JP", "US", "US"], [call.args[0] for call in self.apple.public_storefront.call_args_list])
        self.assertTrue(tower.published_record(self.db, self.release))
        self.assertEqual([], self.release["regions"])
        self.assertEqual(self.release, tower.fetch(self.db, "releases", self.release["id"]))

    def test_unresolved_unknown_excluded_or_changed_countries_never_reduce_the_target(self):
        self.attest("JP", "confirmed")
        for ids in ([], ["ZZZ"], ["CHN", "JPN"], ["JPN"]):
            self.apple.configured_territories.return_value = ids
            with self.assertRaises(ValueError):
                self.verify()
        self.assertFalse(tower.published_record(self.db, self.release))
        self.assertEqual(["JP", "US"], self.proof()["regions"])

    def test_manual_waiting_then_confirm_and_correct(self):
        self.attest("US", "waiting")
        self.assertEqual("waiting", self.proof()["countries"]["US"]["state"])
        self.attest("JP", "confirmed")
        self.assertFalse(tower.published_record(self.db, self.release))
        self.apple.is_published.return_value = False
        with self.assertRaises(ValueError):
            self.attest("US", "confirmed")
        self.apple.is_published.return_value = True
        self.attest("US", "confirmed")
        self.assertTrue(tower.published_record(self.db, self.release))
        self.attest("JP", "unavailable")
        self.assertFalse(tower.published_record(self.db, self.release))
        self.assertEqual("confirmed", self.proof()["countries"]["US"]["state"])

    def test_play_needs_a_scoped_console_readback_and_complete_coverage(self):
        self.release.update(platform="android", id="demo/android/1.2/7/production")
        tower.save_config(self.db, "releases", self.release)
        self.target.update(platform="android", play_console_app_id="2", play_console_developer_id="1", provider="demo")
        self.profile["targets"] = {"android": self.target}
        google = self.stack.enter_context(patch("stores.Google")).return_value
        google.status.return_value = {"active_builds": ["7"]}
        google.is_published.return_value = True
        with self.assertRaises(ValueError):
            self.attest("JP", "confirmed")
        def read(value):
            args = argparse.Namespace(values_json=json.dumps({"regions": value}),
                                      source="https://play.google.com/console/developers/1/app/2")
            tower.save_conditions(self.db, self.target, self.release, args)
        read(["JP", "US"])
        self.attest("JP", "confirmed")
        self.assertFalse(tower.published_record(self.db, self.release))
        for value in (["JP"], "unknown"):
            read(value)
            with self.assertRaises(ValueError):
                self.attest("JP", "confirmed")
        read(["JP", "US"])
        self.attest("US", "confirmed")
        self.assertTrue(tower.published_record(self.db, self.release))
