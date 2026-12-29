"""Generate inspectable benign virtual-card trace; not independent acceptance."""
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model.agent_approval import AgentApprovalHook
from genesis_model.virtual_card_cycle import CAPABILITY, VirtualCardCycle


def run_fixture():
    hook = AgentApprovalHook({"fixture-owner"})
    hook.register_agent("fixture-agent", [CAPABILITY])
    cycle = VirtualCardCycle(hook, "fixture-agent", "fixture-panel", max_ticks=12)
    for action, event in [("toggle_red", None), ("toggle_blue", "green"),
                          ("noop", "red"), ("toggle_green", None)] * 3:
        cycle.step(action, external_card=event)
    return [asdict(t) for t in cycle.history], hook.verify_audit()


def main():
    trace, audit_valid = run_fixture()
    replay, replay_audit_valid = run_fixture()
    checks = {"twelve_ticks": len(trace) == 12, "exact_replay": trace == replay,
              "audit_chain_valid": audit_valid and replay_audit_valid,
              "step_identity_order": [t["command_copy"]["step_id"] for t in trace] == list(range(1, 13)),
              "signed_feedback_has_negative_positive_and_zero": {t["feedback"]["signed_count_error"]
                                                                  for t in trace} == {-1, 0, 1},
              "external_fixture_events_recorded": any(t["external_card"] is not None for t in trace)}
    material = json.dumps(trace, sort_keys=True, separators=(",", ":")).encode()
    report = {"schema": "genesis.virtual-card-qualification/v1", "commit": os.environ.get("GITHUB_SHA"),
              "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
              "classification": "BENIGN_VIRTUAL_CARD_FIXTURE_ONLY", "trace_sha256": hashlib.sha256(material).hexdigest(),
              "independent_acceptance": False, "production_qualified": False,
              "scoped_requirement_ids": ["GEN-REQ-0046-%02d" % i for i in (1, 2, 3, 6)],
              "checks": checks, "trace": trace, "ok": all(checks.values())}
    Path("virtual-card-qualification.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"checks": checks, "ok": report["ok"]}, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
