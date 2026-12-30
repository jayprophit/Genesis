import json, sys, unittest
from unittest.mock import patch
from pathlib import Path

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

    def test_requirements_browser_has_accessible_pagination_and_failure_state(self):
        page = self.routes["/"][0]
        for mark in ('name="viewport"', 'id="req-prev"', 'id="req-next"',
                     'id="req-retry"', 'aria-live="polite"', 'aria-busy="true"',
                     'id="requirements"', 'Acceptance criterion', 'r.ok',
                     'Previous results, if any, are unchanged',
                     'Registry status is not independent verification'):
            self.assertIn(mark, page)
        self.assertNotIn("innerHTML", page)

    def test_coverage_with_isolated_audit_states(self):
        complete = dict(req_type="capability", audited=True, impl_status="IMPLEMENTED",
                        ladder_state="INDEPENDENTLY_VERIFIED")
        research = dict(complete, req_type="research")
        partial = dict(complete, impl_status="PARTIAL", ladder_state="TESTED")
        cases = [
            ([research, dict(complete, audited=False)], 0, 0, None),
            ([research, partial], 1, 0, 0.0),
            ([research, complete, partial], 2, 1, 0.5),
        ]
        for rows, audited, verified, fraction in cases:
            with self.subTest(audited=audited), patch.object(srv, "_cache", {}), \
                    patch.object(srv, "load_requirement_shards", return_value=rows):
                cov = json.loads(srv.routes()["/api/coverage"][0])
                self.assertEqual(cov["research_only_requirements"], 1)
                self.assertEqual(cov["engineering_requirements"], len(rows) - 1)
                self.assertEqual(cov["audited_engineering_requirements"], audited)
                self.assertEqual(cov["verified_implementation_count"], verified)
                self.assertEqual(cov["verified_implementation_fraction"], fraction)
                self.assertEqual(cov["verification_basis"], "REGISTRY_STATUS_ONLY_NOT_INDEPENDENT_PROOF")

    def test_registry_json_shape(self):
        data = json.loads(self.routes["/api/registry"][0])
        self.assertEqual(len(data["parts"]), 12)
        self.assertEqual(len(data["engines"]), 17)
        self.assertEqual(len(data["streams"]), 10)
        self.assertGreaterEqual(len(data["queue"]), 14)
        for b in data["queue"]:
            self.assertIn("objective", b, b.get("id"))
            self.assertIn("state", b)

    def test_requirements_and_coverage_are_consistent(self):
        reqs = json.loads(self.routes["/api/requirements"][0])
        cov = json.loads(self.routes["/api/coverage"][0])
        self.assertGreaterEqual(len(reqs), 21)
        self.assertEqual(cov["known_atomic_requirements"], len(reqs))
        self.assertEqual(cov["research_only_requirements"] + cov["engineering_requirements"], len(reqs))
        self.assertEqual(cov, srv.CapabilityRegistry.load().coverage(reqs))
        self.assertEqual(cov["research_only_requirements"], sum(r["req_type"] == "research" for r in reqs))
        count = cov["verified_implementation_count"]
        audited = cov["audited_engineering_requirements"]
        self.assertIs(type(count), int)
        self.assertGreaterEqual(count, 0)
        self.assertLessEqual(count, audited)
        self.assertEqual(cov["verified_implementation_fraction"], round(count / audited, 4) if audited else None)
        self.assertEqual(cov["actual_implementation_coverage"], "UNKNOWN_UNAUDITED")
        sec45 = [r for r in reqs if r["source_section"] == 45]
        self.assertEqual(len(sec45), 21)
        self.assertTrue(all(r["acceptance"] for r in reqs))


if __name__ == "__main__":
    unittest.main()
