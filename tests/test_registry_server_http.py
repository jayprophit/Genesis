import http.client, json, sys, threading, unittest
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from genesis_model import registry_server as srv  # noqa: E402


class RegistryHttpTests(unittest.TestCase):
    """Real HTTP round trips against an ephemeral loopback server (GEN-DASH-F006)."""

    @classmethod
    def setUpClass(cls):
        srv._cache.clear()
        srv.Handler.allow_remote = False
        cls.httpd = HTTPServer(("127.0.0.1", 0), srv.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def get(self, path, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", path, headers=headers or {})
        r = c.getresponse()
        body = r.read()
        headers = dict(r.getheaders())
        c.close()
        return r.status, headers, body

    def test_index_html_and_security_headers(self):
        code, h, body = self.get("/")
        self.assertEqual(code, 200)
        self.assertIn("text/html", h["Content-Type"])
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertEqual(h["X-Frame-Options"], "DENY")
        self.assertIn("default-src", h["Content-Security-Policy"])
        html = body.decode()
        self.assertIn("textContent", html)
        self.assertNotIn("innerHTML", html)
        self.assertNotIn("http://", html)

    def test_loopback_server_rejects_nonlocal_or_malformed_host(self):
        for host in ("untrusted.invalid", "untrusted.invalid:" + str(self.port),
                     "127.0.0.1:0", "localhost@untrusted.invalid",
                     "127.0.0.1, localhost", "localhost:",
                     "localhost:abc", ""):
            with self.subTest(host=host):
                code, _, body = self.get("/api/requirements", {"Host": host})
                self.assertEqual(code, 403)
                self.assertEqual(json.loads(body), {"error": "loopback host required"})
        for host in ("localhost:" + str(self.port), "127.0.0.1:" + str(self.port)):
            with self.subTest(host=host):
                self.assertEqual(self.get("/api/coverage", {"Host": host})[0], 200)

    def test_http_rejects_duplicate_and_missing_host(self):
        for host_lines in ("", "Host: localhost:" + str(self.port) + "\r\nHost: localhost:" + str(self.port) + "\r\n"):
            with self.subTest(host_lines=host_lines):
                c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
                c.connect()
                c.sock.sendall(("GET /api/coverage HTTP/1.1\r\n" + host_lines + "Connection: close\r\n\r\n").encode())
                r = c.response_class(c.sock)
                r.begin()
                self.assertEqual(r.status, 403)
                r.read()
                c.close()

    def test_pagination_rejects_ambiguous_or_blank_values(self):
        for query in ("limit=", "offset=", "limit=2&limit=3", "offset=0&offset=2",
                      "unknown=5", "limit=3&offset=0&offset=4"):
            with self.subTest(query=query):
                code, _, body = self.get("/api/requirements?" + query)
                self.assertEqual(code, 400)
                self.assertEqual(json.loads(body), {"error": "bad query"})
        self.assertEqual(len(json.loads(self.get("/api/requirements?limit=3&offset=2")[2])), 3)

    def test_coverage_route(self):
        code, h, body = self.get("/api/coverage")
        self.assertEqual(code, 200)
        self.assertIn("application/json", h["Content-Type"])
        cov = json.loads(body)
        self.assertEqual(cov["parts_total"], 12)
        self.assertIn("verified_implementation_fraction", cov)

    def test_requirements_pagination_and_bad_query(self):
        code, _, body = self.get("/api/requirements?limit=5")
        self.assertEqual(code, 200)
        rows = json.loads(body)
        self.assertLessEqual(len(rows), 5)
        code, _, _ = self.get("/api/requirements?limit=abc")
        self.assertEqual(code, 400)
        code, _, body = self.get("/api/requirements?limit=9999")
        self.assertEqual(code, 200)
        self.assertLessEqual(len(json.loads(body)), 500)

    def test_browser_page_size_covers_all_requirements_exactly(self):
        cov = json.loads(self.get("/api/coverage")[2])
        expected = json.loads(srv.routes()["/api/requirements"][0])
        observed = []
        for offset in range(0, cov["known_atomic_requirements"], 25):
            code, headers, body = self.get("/api/requirements?limit=25&offset=" + str(offset))
            self.assertEqual(code, 200)
            self.assertEqual(len(body), int(headers["Content-Length"]))
            observed.extend(json.loads(body))
        self.assertEqual(observed, expected)
        self.assertEqual(len({r["req_id"] for r in observed}), cov["known_atomic_requirements"])

    def test_unknown_route_404_and_generic_errors(self):
        code, _, body = self.get("/api/does-not-exist")
        self.assertEqual(code, 404)
        self.assertEqual(json.loads(body), {"error": "not found"})
        self.assertEqual(srv.Handler.allow_remote, False)

    def test_oversized_json_returns_complete_error_not_truncated_success(self):
        # Force a response over the cap without altering the repository's registry.
        with patch.object(srv, "MAX_BODY", 512):
            code, h, body = self.get("/api/registry")
            self.assertEqual(code, 413)
            self.assertLessEqual(len(body), 512)
            self.assertEqual(int(h["Content-Length"]), len(body))
            self.assertEqual(json.loads(body)["error"], "response too large")

    def test_large_requirement_page_can_be_retried_without_losing_rows(self):
        # A multi-byte record must never be sliced into invalid UTF-8/JSON.
        with patch.dict(srv._cache["snap"], {"requirements": [
            {"req_id": "one", "description": "é" * 80},
            {"req_id": "two", "description": "é" * 80},
        ]}), patch.object(srv, "MAX_BODY", 640):
            code, h, body = self.get("/api/requirements?limit=2")
            self.assertEqual(code, 413)
            self.assertEqual(json.loads(body)["error"], "response too large")
            seen = []
            for offset in (0, 1):
                code, _, body = self.get("/api/requirements?limit=1&offset=" + str(offset))
                self.assertEqual(code, 200)
                seen.extend(json.loads(body))
            self.assertEqual([r["req_id"] for r in seen], ["one", "two"])

    def test_response_size_cap(self):
        code, h, body = self.get("/api/registry")
        self.assertEqual(code, 200)
        self.assertLessEqual(len(body), srv.MAX_BODY)
        self.assertEqual(int(h["Content-Length"]), len(body))


if __name__ == "__main__":
    unittest.main()
