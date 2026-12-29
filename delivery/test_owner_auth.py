"""Exercise the owner boundary without prompting a real account or contacting a store."""
import base64
import json
import os
import subprocess
import unittest
from unittest.mock import patch

import owner_auth


def simulated_owner(test):
    """Only installed by tests. A receipt matches one exact request and one simulated Mac."""
    receipts = {}

    def answer(request):
        fields = dict(request)
        if "verify" in fields:
            token = fields.pop("verify")
            return "verified" if receipts.get(token) == fields else "invalid"
        if fields["purpose"] in ("submit", "publish"):
            return "authorized"
        token = base64.b64encode(os.urandom(64)).decode()
        receipts[token] = fields
        return token

    native = patch("owner_auth._native", side_effect=answer)
    test.addCleanup(native.stop)
    return native.start()


class OwnerTests(unittest.TestCase):
    def test_verification_only_matches_the_signed_fields(self):
        native = simulated_owner(self)
        args = ("save-submit", "sample/ios/1/1/production", "packet")
        proof = owner_auth.authorize(*args)
        self.assertTrue(owner_auth.valid(proof, *args))
        self.assertFalse(owner_auth.valid(proof, "save-publish", *args[1:]))
        self.assertFalse(owner_auth.valid(proof, args[0], "other", args[2]))
        self.assertFalse(owner_auth.valid(proof, *args[:2], "other"))
        self.assertFalse(owner_auth.valid(proof, *args, automatic=True))
        self.assertFalse(owner_auth.valid({**proof, "at": "another-time"}, *args))
        for fake in [None, True, "person", {"purpose": args[0], "at": "today", "signature": "approved"}]:
            self.assertFalse(owner_auth.valid(fake, *args))
        self.assertTrue(all("verify" in c.args[0] for c in native.call_args_list[1:]))

    def test_non_mac_and_no_environment_bypass(self):
        with patch.dict(os.environ, {"LAUNCHTOWER_OWNER_APPROVED": "true"}), patch("owner_auth.sys.platform", "linux"), \
                patch("owner_auth.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "Mac"):
                owner_auth.authorize("submit", "sample", "packet")
            run.assert_not_called()

    def test_cancellation_timeout_or_unexpected_output_fails_closed(self):
        # The native bridge imports pwd only on a Mac.
        with patch("owner_auth.sys.platform", "darwin"), patch("owner_auth.subprocess.run") as run:
            for code, data in [(2, b"authorized"), (3, b""), (4, b""), (0, b"yes"), (0, b"verified"), (0, b"")]:
                run.return_value = subprocess.CompletedProcess([], code, data, b"")
                with self.assertRaises(ValueError):
                    owner_auth.authorize("submit", "sample", "packet")
            for error in [OSError(), subprocess.TimeoutExpired([], 100)]:
                run.side_effect = error
                with self.assertRaises(ValueError):
                    owner_auth.authorize("publish", "sample", "packet")
            self.assertNotIn("DYLD_INSERT_LIBRARIES", run.call_args.kwargs["env"])
            self.assertEqual("/usr/bin/swift", run.call_args.args[0][0])
