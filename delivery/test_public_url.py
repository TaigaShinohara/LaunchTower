import contextlib
import importlib.util
import io
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import pages

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def answers(*addresses):
    return lambda host, port, **_: [(2, 1, 6, "", (address, port)) for address in addresses]


class PublicUrlTests(unittest.TestCase):
    def setUp(self):
        self.guard = pages.public_url()

    def test_addresses_inside_the_machine_or_its_network_are_refused(self):
        for host in ("localhost", "app.localhost", "printer.local", "db.internal", "intranet", "127.0.0.1", "127.1",
                     "0x7f000001", "2130706433", "10.0.0.5", "172.16.0.1", "192.168.1.1", "169.254.169.254", "0.0.0.0",
                     "100.64.0.1", "[::1]", "[fe80::1]", "[fd00::1]", "[::ffff:127.0.0.1]", "[64:ff9b::7f00:1]", "224.0.0.1"):
            with self.subTest(host=host):
                self.assertFalse(self.guard.is_public(f"https://{host}/privacy", resolve=answers("93.184.216.34")))

    def test_a_public_name_that_leads_inside_is_refused(self):
        for found in (("10.0.0.5",), ("93.184.216.34", "127.0.0.1"), ("::1",)):
            with self.subTest(found=found):
                self.assertFalse(self.guard.is_public("https://example.com/", resolve=answers(*found)))

    def test_public_addresses_are_allowed(self):
        self.assertTrue(self.guard.is_public("https://example.com/privacy", resolve=answers("93.184.216.34")))
        self.assertTrue(self.guard.is_public("https://93.184.216.34/", resolve=answers()))
        self.assertTrue(self.guard.is_public("https://example.com/", resolve=answers("198.18.0.7")))

    def test_other_schemes_are_refused(self):
        for url in ("file:///etc/passwd", "ftp://example.com/", "https:///x", "https://example.com:99999/"):
            with self.subTest(url=url):
                self.assertFalse(self.guard.is_public(url, resolve=answers("93.184.216.34")))

    def test_nothing_is_sent_to_a_local_server(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                self.send_response(200)
                self.end_headers()
            do_HEAD = do_GET

        server = HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.assertEqual(pages.probe(f"http://127.0.0.1:{server.server_port}/secret"), pages.NOT_PUBLIC)
        self.assertEqual(seen, [])

    def test_a_redirect_inside_is_refused_and_a_public_one_is_followed(self):
        handler = self.guard._PublicRedirects()
        request = urllib.request.Request("https://example.com/", method="HEAD")
        with self.assertRaises(self.guard.NotPublic):
            handler.redirect_request(request, None, 302, "Found", {}, "http://169.254.169.254/latest/meta-data/")
        self.assertIsNotNone(handler.redirect_request(request, None, 302, "Found", {}, "https://93.184.216.34/next"))

    def test_pages_check_rejects_a_local_address(self):
        result = pages.check(None, ["https://127.0.0.1/privacy"])
        self.assertEqual(result["urls"][0]["state"], "rejected")
        opened = pages.check(None, ["https://example.com/privacy"], fetch=lambda url: 200)
        self.assertEqual(opened["urls"][0]["state"], "open")


class MetadataAuditUrlTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("metadata_audit_for_urls", SCRIPTS / "metadata-audit.py")
        self.audit = importlib.util.module_from_spec(spec)
        with patch("sys.path", [str(SCRIPTS), *__import__("sys").path]):
            spec.loader.exec_module(self.audit)
            import public_url
        self.public_url = public_url

    def findings(self, url):
        with contextlib.redirect_stderr(io.StringIO()):
            found = self.audit.audit_fields({"privacy_url": url}, check_urls=True)
        return [f for f in found if f["rule"] == "BOTH-UNREACHABLE-METADATA-URL"]

    def test_a_local_url_is_a_high_finding(self):
        found = self.findings("http://127.0.0.1:9/privacy")
        self.assertEqual([f["severity"] for f in found], ["high"])
        self.assertIn("not opened", found[0]["message"])

    def test_a_public_url_that_loads_and_one_that_does_not(self):
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *_): return False

        with patch.object(self.public_url, "open_public", return_value=Response()):
            self.assertEqual(self.findings("https://example.com/privacy"), [])
        missing = urllib.error.HTTPError("https://example.com/privacy", 404, "Not Found", {}, None)
        with patch.object(self.public_url, "open_public", side_effect=missing):
            self.assertEqual([f["severity"] for f in self.findings("https://example.com/privacy")], ["high"])


if __name__ == "__main__":
    unittest.main()
