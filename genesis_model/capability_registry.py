"""Genesis master requirements & capability registry - core (stdlib only).

Extends the neurocognitive crosswalk (``genesis_model/crosswalk.py``) with the
programme-level records of the absorbed "Chinese Robotics Platforms" research:
Parts I-XII (their section ranges), the 17 cross-cutting engine responsibilities
(section 375), the P0-P9 development streams (section 377), the 12-level
maturity ladder, the information-handling taxonomy (section 365) and the batch
queue (Autonomous Batch Execution protocol).

ALL records are PROPOSAL-ONLY. Conceptual drafting is not implementation:
``implemented_fraction`` stays 0.0 and every entry carries an explicit
``implementation_status``; only audited evidence may change that.
"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "registry" / "CAPABILITY_REGISTRY.json"
SCHEMA = "genesis.capability-registry/v1"
LADDER = ["DISCOVERED", "RESEARCHED", "MAPPED", "SPECIFIED", "BUILT", "CONNECTED",
          "SIMULATED", "TESTED", "BENCHMARKED", "FINE-TUNED", "INDEPENDENTLY_VERIFIED",
          "PRODUCTION_QUALIFIED"]
BATCH_STATES = ["PENDING", "READY", "LEASED", "IN_PROGRESS", "IMPLEMENTED", "TESTING",
                "VERIFIED", "PUBLISHED", "CI_VERIFIED", "INDEPENDENT_REVIEW", "ACCEPTED",
                "COMPLETE", "BLOCKED", "FAILED", "INTERRUPTED", "RECONCILIATION_REQUIRED",
                "ROLLED_BACK", "SUPERSEDED", "RESEARCH_ONLY"]


class RegistryError(ValueError):
    """Raised when the capability registry is malformed."""


def _unique(ids, what):
    if None in ids or len(set(ids)) != len(ids):
        raise RegistryError("%s ids must be present and unique" % what)


class CapabilityRegistry:
    def __init__(self, data: dict):
        if not isinstance(data, dict) or data.get("schema") != SCHEMA:
            raise RegistryError("unsupported capability registry schema")
        self.schema = SCHEMA
        self.status = data.get("status", "")
        self.parts = data.get("parts", [])
        self.engines = data.get("engines", [])
        self.streams = data.get("streams", [])
        self.ladder = data.get("ladder", [])
        self.information_categories = data.get("information_categories", [])
        self.batches = data.get("batches", [])
        self.links = data.get("links", {})
        self.reported_sections = int(data.get("conceptual_sections_reported", 0))
        if not (self.parts and self.engines and self.streams and self.ladder):
            raise RegistryError("registry requires parts, engines, streams and ladder")
        if self.ladder != LADDER:
            raise RegistryError("ladder must match the 12-level maturity ladder")
        self._validate()

    def _validate(self) -> None:
        _unique([p.get("id") for p in self.parts], "part")
        _unique([e.get("id") for e in self.engines], "engine")
        _unique([s.get("id") for s in self.streams], "stream")
        for p in self.parts:
            if p.get("status") not in ("DRAFTED", "UPCOMING", "UNKNOWN"):
                raise RegistryError("bad part status: %r" % (p.get("status"),))
            if not isinstance(p.get("sections"), str):
                raise RegistryError("part sections must be a string")
            if p.get("implementation_status") not in (None, "NOT_IMPLEMENTED", "PARTIAL"):
                raise RegistryError("bad part implementation_status")
        for e in self.engines:
            if not e.get("responsibility"):
                raise RegistryError("engine needs a responsibility")
            if e.get("status") not in ("PROPOSED", "PARTIAL"):
                raise RegistryError("bad engine status: %r" % (e.get("status"),))
            if e.get("stream") and e["stream"] not in {s["id"] for s in self.streams}:
                raise RegistryError("engine references unknown stream %r" % e["stream"])
        for s in self.streams:
            if not s.get("stream"):
                raise RegistryError("stream needs a name")
        for b in self.batches:
            if b.get("state") not in BATCH_STATES:
                raise RegistryError("bad batch state: %r" % (b.get("state"),))

    @classmethod
    def load(cls, path: str | Path | None = None) -> "CapabilityRegistry":
        p = Path(path) if path is not None else DEFAULT_PATH
        try:
            return cls(json.loads(p.read_text()))
        except FileNotFoundError as exc:
            raise RegistryError("capability registry not found: %s" % p) from exc
        except json.JSONDecodeError as exc:
            raise RegistryError("capability registry is not valid JSON: %s" % exc) from exc

    # ---- queries ---------------------------------------------------------
    def part(self, part_id: str) -> dict:
        for p in self.parts:
            if p["id"] == part_id:
                return p
        raise KeyError(part_id)

    def drafted_parts(self) -> list[dict]:
        return [p for p in self.parts if p["status"] == "DRAFTED"]

    def engine(self, engine_id: str) -> dict:
        for e in self.engines:
            if e["id"] == engine_id:
                return e
        raise KeyError(engine_id)

    def stream(self, stream_id: str) -> dict:
        for s in self.streams:
            if s["id"] == stream_id:
                return s
        raise KeyError(stream_id)

    def engines_by_status(self, status: str) -> list[dict]:
        return [e for e in self.engines if e["status"] == status]

    def engines_for_stream(self, stream_id: str) -> list[dict]:
        return [e for e in self.engines if e.get("stream") == stream_id]

    def batches_by_state(self, state: str) -> list[dict]:
        return [b for b in self.batches if b.get("state") == state]

    def next_batch(self) -> dict | None:
        for b in self.batches:
            if b.get("state") in ("READY", "PENDING"):
                return b
        return None

    def find(self, text: str) -> dict:
        needle = text.strip().lower()
        if not needle:
            return {"parts": [], "engines": [], "streams": []}
        return {
            "parts": [p for p in self.parts if needle in json.dumps(p).lower()],
            "engines": [e for e in self.engines if needle in json.dumps(e).lower()],
            "streams": [s for s in self.streams if needle in json.dumps(s).lower()],
        }

    def coverage(self) -> dict:
        total = len(self.parts)
        drafted = len(self.drafted_parts())
        return {
            "parts_total": total,
            "parts_drafted": drafted,
            "conceptual_drafted_fraction": round(drafted / total, 4) if total else 0.0,
            "conceptual_sections_reported": self.reported_sections,
            "engines_total": len(self.engines),
            "engines_partial": len(self.engines_by_status("PARTIAL")),
            "engines_proposed": len(self.engines_by_status("PROPOSED")),
            "streams_total": len(self.streams),
            "ladder_levels": len(self.ladder),
            "batches_total": len(self.batches),
            "batches_complete": len(self.batches_by_state("COMPLETE")),
            "implemented_fraction": 0.0,
            "note": "conceptual drafting fraction only; no entry has audited implementation evidence",
        }

    def link_report(self, crosswalk_layers: list[str] | None = None) -> dict:
        linked = set()
        for item in list(self.parts) + list(self.engines):
            linked.update(item.get("crosswalk_layers", []))
        return {
            "layers_referenced": sorted(linked),
            "layers_unknown": sorted(linked - set(crosswalk_layers)) if crosswalk_layers else [],
            "linked_count": len(linked),
        }


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="genesis-model capability-registry",
                                 description="Query the Genesis master capability registry")
    ap.add_argument("--registry", default=None)
    sub = ap.add_subparsers(dest="cmd")
    for name in ("stats", "validate", "parts", "engines", "streams", "batches", "next"):
        sub.add_parser(name)
    f = sub.add_parser("find")
    f.add_argument("text")
    args = ap.parse_args(argv)
    try:
        reg = CapabilityRegistry.load(args.registry)
    except RegistryError as exc:
        print("capability registry error: %s" % exc)
        return 2
    cmd = args.cmd or "stats"
    if cmd == "validate":
        print("valid: %d parts, %d engines, %d streams, %d batches, %d ladder levels"
              % (len(reg.parts), len(reg.engines), len(reg.streams), len(reg.batches), len(reg.ladder)))
    elif cmd == "parts":
        for p in reg.parts:
            print("%-9s %-8s sections %-18s %s" % (p["id"], p["status"], p["sections"], p["title"]))
    elif cmd == "engines":
        for e in reg.engines:
            print("%-24s %-9s %-4s %s" % (e["id"], e["status"], e.get("stream", ""), e["responsibility"]))
    elif cmd == "streams":
        for s in reg.streams:
            print("%-3s %s" % (s["id"], s["stream"]))
    elif cmd == "batches":
        for b in reg.batches:
            print("%-6s %-12s %s" % (b["id"], b["state"], b["objective"]))
    elif cmd == "next":
        b = reg.next_batch()
        print(b["id"] + ": " + b["objective"] if b else "no eligible batch")
    elif cmd == "find":
        hits = reg.find(args.text)
        for p in hits["parts"]:
            print("part    %s  %s" % (p["id"], p["title"]))
        for e in hits["engines"]:
            print("engine  %s  %s" % (e["id"], e["responsibility"]))
        for s in hits["streams"]:
            print("stream  %s  %s" % (s["id"], s["stream"]))
        print("%d hit(s)" % (len(hits["parts"]) + len(hits["engines"]) + len(hits["streams"])))
    else:
        cov = reg.coverage()
        print("schema: %s" % reg.schema)
        print("status: %s" % reg.status)
        print("parts: %d drafted / %d (%.1f%% conceptual)"
              % (cov["parts_drafted"], cov["parts_total"], 100 * cov["conceptual_drafted_fraction"]))
        print("conceptual sections reported: %d" % cov["conceptual_sections_reported"])
        print("engines: %d (%d partial, %d proposed)" % (cov["engines_total"], cov["engines_partial"], cov["engines_proposed"]))
        print("streams: %d  ladder levels: %d" % (cov["streams_total"], cov["ladder_levels"]))
        print("batches: %d (%d complete)" % (cov["batches_total"], cov["batches_complete"]))
        print("implemented: %.1f%%" % (100 * cov["implemented_fraction"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
