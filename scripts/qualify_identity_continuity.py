"""Execute each exact scoped identity/temporal citation and emit a fail-closed local fixture report."""
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from genesis_model.capability_registry import load_requirement_shards


class Receipt(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.started = []
        self.passed = []
    def startTest(self, test):
        super().startTest(test)
        self.started.append(test.id())
    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.append(test.id())


def main():
    rows = [r for r in load_requirement_shards()
            if r["source_section"] in (58, 62) and r["impl_status"] == "PARTIAL"]
    refs = sorted({ref for row in rows for ref in row["scoped_evidence"]["tests"]})
    receipts = {}
    for ref in refs:
        path, qual = ref.split(":")
        node = path.removesuffix(".py").replace("/", ".") + "." + qual
        suite = unittest.defaultTestLoader.loadTestsFromName(node)
        result = Receipt()
        suite.run(result)
        passed = (suite.countTestCases() == 1 and result.testsRun == 1 and result.started == [node]
                  and result.passed == [node] and result.wasSuccessful()
                  and not result.skipped and not result.expectedFailures and not result.unexpectedSuccesses)
        receipts[ref] = {"test_id": node, "started": result.started, "passed": passed,
                         "tests_run": result.testsRun, "skipped": len(result.skipped),
                         "expected_failures": len(result.expectedFailures),
                         "errors": len(result.errors), "failures": len(result.failures)}
    paths = {r["scoped_evidence"]["implementation"] for r in rows}
    paths.update(ref.split(":")[0] for ref in refs)
    paths.update(str(p.relative_to(ROOT)) for p in (ROOT / "registry/requirements").glob("shard-000[67].json"))
    paths.update(["genesis_model/identity.py","genesis_model/ghost.py","genesis_model/runtime.py","genesis_model/platform_services.py","genesis_model/native_hive.py","genesis_model/tools.py","genesis_model/hybrid_memory.py","genesis_model/memory_layers.py","scripts/qualify_identity_continuity.py", ".github/workflows/genesis-registry-ci.yml"])
    report = {
        "schema": "genesis.identity-continuity-qualification/v1",
        "commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "classification": "LOCAL_IDENTITY_CONTINUITY_FIXTURE_ONLY",
        "source_sha256": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in sorted(paths)},
        "distinct_citations": len(refs),
        "positive_citations": sum(r["passed"] for r in receipts.values()),
        "requirements": [{"id": r["req_id"], "all_scoped_tests_passed": all(receipts[x]["passed"] for x in r["scoped_evidence"]["tests"]),
                          "citations": r["scoped_evidence"]["tests"], "limitations": r["scoped_evidence"]["limitations"],
                          "independent_acceptance": False} for r in rows],
        "receipts": receipts,
        "independent_acceptance": False,
        "full_implementation_verified": False,
    }
    (ROOT / "identity-continuity-qualification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"{report['positive_citations']}/{report['distinct_citations']} exact positive citations; {len(rows)} partial scoped requirements")
    return 0 if refs and len(rows) and all(r["passed"] for r in receipts.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
