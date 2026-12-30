import json, sys, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from genesis_model import registry_server as srv  # noqa: E402


class RegistryServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.routes = srv.routes()

    def test_four_read_only_routes(self):
        self.assertEqual(sorted(self.routes), ["/", "/api/coverage", "/api/registry", "/api/requirements"])
        self.assertNotIn("/api/write", self.routes)

    def test_page_is_self_contained_and_reads_api(self):
        page, ctype = self.routes["/"]
        self.assertTrue(ctype.startswith("text/html"))
        self.assertIn("/api/coverage", page)
        self.assertIn("/api/registry", page)
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)  # no external assets: page stays offline-safe

    def test_registry_json_shape(self):
        data = json.loads(self.routes["/api/registry"][0])
        self.assertEqual(len(data["parts"]), 12)
        self.assertEqual(len(data["engines"]), 17)
        self.assertEqual(len(data["streams"]), 10)
        self.assertGreaterEqual(len(data["queue"]), 14)
        for b in data["queue"]:
            self.assertIn("objective", b, b.get("id"))
            self.assertIn("state", b)

    def test_coverage_route_tracks_engineering_audits(self):
        research = dict(req_type="research", audited=True, impl_status="IMPLEMENTED",
                        ladder_state="INDEPENDENTLY_VERIFIED")
        partial = dict(research, req_type="capability", impl_status="PARTIAL")
        verified = dict(research, req_type="capability")
        for rows, count, fraction in (
            ([research], 0, None),
            ([research, partial], 0, 0.0),
            ([research, partial, verified], 1, 0.5),
        ):
            with self.subTest(rows=len(rows)), patch.object(srv, "_cache", {}), \
                    patch.object(srv, "load_requirement_shards", return_value=rows):
                cov = json.loads(srv.routes()["/api/coverage"][0])
                self.assertEqual(cov["verified_implementation_count"], count)
                self.assertEqual(cov["verified_implementation_fraction"], fraction)

    def test_requirements_and_coverage_are_consistent(self):
        reqs = json.loads(self.routes["/api/requirements"][0])
        cov = json.loads(self.routes["/api/coverage"][0])
        self.assertGreaterEqual(len(reqs), 21)
        self.assertEqual(cov["known_atomic_requirements"], len(reqs))
        self.assertEqual(cov["research_only_requirements"] + cov["engineering_requirements"], len(reqs))
        expected = srv.CapabilityRegistry.load(srv.DEFAULT_PATH).coverage(reqs)
        for key in ("audited_engineering_requirements", "verified_implementation_count",
                    "verified_implementation_fraction"):
            self.assertEqual(cov[key], expected[key], key)
        self.assertEqual(cov["actual_implementation_coverage"], "UNKNOWN_UNAUDITED")
        sec45 = [r for r in reqs if r["source_section"] == 45]
        self.assertEqual(len(sec45), 21)
        self.assertTrue(all(r["acceptance"] for r in reqs))


if __name__ == "__main__":
    unittest.main()
