"""Genesis master requirements & capability registry - core (stdlib only).

Extends the neurocognitive crosswalk (genesis_model/crosswalk.py) with the
programme records of the absorbed "Chinese Robotics Platforms" research:
Parts I-XII, the 17 engine responsibilities (section 375), the P0-P9 streams
(section 377), the 12-level maturity ladder, the information taxonomy
(section 365), the batch queue and (BATCH-02A) requirement shards.

Proposal-only: nothing here is implementation evidence.  BATCH-02A fixes:
  * F001 - coverage separates *verified* implementation (0) from *actual*
           implementation coverage, which is UNKNOWN_UNAUDITED; fractions with
           a zero/unknown denominator are reported as None (not 0.0).
  * F004 - next_batch() consumes the authoritative queue: registry batches
           merged with registry/BATCH_02A_REVIEW_RECONCILIATION.json
           ("batch_queue_revised") when that record is present.
"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "registry" / "CAPABILITY_REGISTRY.json"
REVIEW_PATH = Path(__file__).resolve().parents[1] / "registry" / "BATCH_02A_REVIEW_RECONCILIATION.json"
SHARD_DIR = Path(__file__).resolve().parents[1] / "registry" / "requirements"
SCHEMA = "genesis.capability-registry/v1"
SHARD_SCHEMA = "genesis.requirement-shard/v1"
LADDER = ["DISCOVERED", "RESEARCHED", "MAPPED", "SPECIFIED", "BUILT", "CONNECTED",
          "SIMULATED", "TESTED", "BENCHMARKED", "FINE-TUNED", "INDEPENDENTLY_VERIFIED",
          "PRODUCTION_QUALIFIED"]
BATCH_STATES = ["PENDING", "READY", "LEASED", "IN_PROGRESS", "IMPLEMENTED", "TESTING",
                "VERIFIED", "PUBLISHED", "CI_VERIFIED", "INDEPENDENT_REVIEW", "ACCEPTED",
                "COMPLETE", "BLOCKED", "FAILED", "INTERRUPTED", "RECONCILIATION_REQUIRED",
                "ROLLED_BACK", "SUPERSEDED", "RESEARCH_ONLY"]
IMPL_STATUS = ["UNKNOWN_UNAUDITED", "NOT_IMPLEMENTED", "PARTIAL", "IMPLEMENTED", "UNMAPPED"]
REQ_FIELDS = ["req_id", "name", "description", "req_type", "source_part", "source_section",
              "parent", "engine", "project", "stream", "evidence_class", "mapping_class",
              "ladder_state", "impl_status", "acceptance", "dependencies"]


class RegistryError(ValueError):
    """Raised when the capability registry or a shard is malformed."""


def _unique(ids, what):
    if None in ids or len(set(ids)) != len(ids):
        raise RegistryError("%s ids must be present and unique" % what)


class CapabilityRegistry:
    def __init__(self, data: dict, review: dict | None = None):
        if not isinstance(data, dict) or data.get("schema") != SCHEMA:
            raise RegistryError("unsupported capability registry schema")
        self.schema = SCHEMA
        self.status = data.get("status", "")
        self.parts = data.get("parts", [])
        self.engines = data.get("engines", [])
        self.streams = data.get("streams", [])
        self.ladder = data.get("ladder", [])
        self.information_categories = data.get("information_categories", [])
        self.batches = list(data.get("batches", []))
        self.links = data.get("links", {})
        self.reported_sections = int(data.get("conceptual_sections_reported", 0))
        if not (self.parts and self.engines and self.streams and self.ladder):
            raise RegistryError("registry requires parts, engines, streams and ladder")
        if self.ladder != LADDER:
            raise RegistryError("ladder must match the 12-level maturity ladder")
        self._validate()
        self.review = review or {}
        self.queue = self._merge_queue(self.batches, self.review.get("batch_queue_revised"))

    # ---- queue / review integration (F004) --------------------------------
    @staticmethod
    def _merge_queue(base: list[dict], revised: list[dict] | None) -> list[dict]:
        merged = {b["id"]: dict(b) for b in base}
        for b in revised or []:
            if "id" not in b:
                raise RegistryError("revised batch needs an id")
            if b.get("state") not in BATCH_STATES:
                raise RegistryError("bad revised batch state: %r" % (b.get("state"),))
            if b["id"] in merged:
                merged[b["id"]].update({k: v for k, v in b.items() if k != "id"})
            else:
                merged[b["id"]] = dict(b)
        order = [b["id"] for b in (revised or [])]
        order += [b["id"] for b in base if b["id"] not in order]
        for batch in merged.values():
            batch.setdefault("objective", batch.get("note", ""))
        seen, out = set(), []
        for bid in order:
            rec = merged[bid]
            for pre in rec.get("prerequisites", []):
                if pre not in seen:
                    raise RegistryError("batch %s prerequisite %s not earlier in queue" % (bid, pre))
            seen.add(bid)
            out.append(rec)
        return out

    def _validate(self) -> None:
        _unique([p.get("id") for p in self.parts], "part")
        _unique([e.get("id") for e in self.engines], "engine")
        _unique([s.get("id") for s in self.streams], "stream")
        _unique([b.get("id") for b in self.batches], "batch")
        stream_ids = {s["id"] for s in self.streams}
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
            if e.get("stream") and e["stream"] not in stream_ids:
                raise RegistryError("engine references unknown stream %r" % e["stream"])
        for s in self.streams:
            if not s.get("stream"):
                raise RegistryError("stream needs a name")
        for b in self.batches:
            if b.get("state") not in BATCH_STATES:
                raise RegistryError("bad batch state: %r" % (b.get("state"),))

    @classmethod
    def load(cls, path: str | Path | None = None, review_path: str | Path | None = None) -> "CapabilityRegistry":
        p = Path(path) if path is not None else DEFAULT_PATH
        try:
            data = json.loads(p.read_text())
        except FileNotFoundError as exc:
            raise RegistryError("capability registry not found: %s" % p) from exc
        except json.JSONDecodeError as exc:
            raise RegistryError("capability registry is not valid JSON: %s" % exc) from exc
        rp = Path(review_path) if review_path is not None else (p.parent / REVIEW_PATH.name)
        review = None
        if rp.exists():
            try:
                review = json.loads(rp.read_text())
            except json.JSONDecodeError as exc:
                raise RegistryError("review record is not valid JSON: %s" % exc) from exc
        return cls(data, review)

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
        return [b for b in self.queue if b.get("state") == state]

    def next_batch(self) -> dict | None:
        for b in self.queue:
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

    def coverage(self, requirements: list[dict] | None = None) -> dict:
        """Verified vs actual (unaudited) implementation coverage (F001)."""
        total = len(self.parts)
        drafted = len(self.drafted_parts())
        reqs = list(requirements or [])
        research = sum(r.get("req_type") == "research" for r in reqs)
        audited = sum(1 for r in reqs if r.get("audited") is True)
        audited_engineering = [r for r in reqs if r.get("audited") is True
                               and r.get("req_type") not in (None, "research")]
        # A maturity label alone cannot promote an unaudited, partial, or
        # research-only record to implementation coverage.
        verified = sum(1 for r in audited_engineering
                       if r.get("impl_status") == "IMPLEMENTED" and r.get("ladder_state") in
                       ("INDEPENDENTLY_VERIFIED", "PRODUCTION_QUALIFIED"))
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
            "batches_total": len(self.queue),
            "batches_complete": len(self.batches_by_state("COMPLETE")),
            "known_atomic_requirements": len(reqs),
            "research_only_requirements": research,
            "engineering_requirements": len(reqs) - research,
            "audited_requirements": audited,
            "audited_engineering_requirements": len(audited_engineering),
            "verified_implementation_count": verified,
            "verified_implementation_fraction": (round(verified / len(audited_engineering), 4)
                                                 if audited_engineering else None),
            "verification_basis": "REGISTRY_STATUS_ONLY_NOT_INDEPENDENT_PROOF",
            "actual_implementation_coverage": "UNKNOWN_UNAUDITED",
            "note": "verified fraction is None when no engineering requirement has been audited; "
                    "registry status is not independent evidence; 0 verified does not mean 0 implemented",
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


def validate_shard(data: dict, known_ids: set[str] | None = None) -> list[dict]:
    """Validate one requirement shard; returns the requirement list."""
    if not isinstance(data, dict) or data.get("schema") != SHARD_SCHEMA:
        raise RegistryError("unsupported requirement shard schema")
    reqs = data.get("requirements", [])
    if not isinstance(reqs, list) or not reqs:
        raise RegistryError("shard has no requirements")
    ids = []
    for r in reqs:
        missing = [f for f in REQ_FIELDS if f not in r]
        if missing:
            raise RegistryError("requirement missing fields: %s" % ", ".join(missing))
        if r["ladder_state"] not in LADDER:
            raise RegistryError("bad ladder_state %r" % r["ladder_state"])
        if r["impl_status"] not in IMPL_STATUS:
            raise RegistryError("bad impl_status %r" % r["impl_status"])
        if not r.get("acceptance"):
            raise RegistryError("requirement %s has no acceptance criteria" % r["req_id"])
        if r["ladder_state"] in ("INDEPENDENTLY_VERIFIED", "PRODUCTION_QUALIFIED"):
            ref = r.get("verification_ref")
            if not (isinstance(ref, dict) and ref.get("evidence_id") and ref.get("commit")
                    and ref.get("independent") is True and ref.get("result") == "pass"):
                raise RegistryError("requirement %s claims %s without a valid independent verification_ref"
                                    % (r["req_id"], r["ladder_state"]))
        ids.append(r["req_id"])
    _unique(ids, "requirement")
    if known_ids:
        clash = sorted(set(ids) & set(known_ids))
        if clash:
            raise RegistryError("duplicate requirement ids across shards: %s" % ", ".join(clash))
    return reqs


def load_requirement_shards(shard_dir: str | Path | None = None) -> list[dict]:
    """Load and cross-validate every registry/requirements/shard-*.json file."""
    d = Path(shard_dir) if shard_dir is not None else SHARD_DIR
    out: list[dict] = []
    for path in sorted(d.glob("shard-*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise RegistryError("invalid requirement shard: %s" % path.name) from exc
        reqs = validate_shard(data)
        validate_shard({"schema": SHARD_SCHEMA, "requirements": reqs}, known_ids={r["req_id"] for r in out})
        out.extend(reqs)
    return out


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="genesis-model capability-registry",
                                 description="Query the Genesis master capability registry")
    ap.add_argument("--registry", default=None)
    sub = ap.add_subparsers(dest="cmd")
    for name in ("stats", "validate", "parts", "engines", "streams", "batches", "next", "coverage"):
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
        try:
            reqs = load_requirement_shards(Path(args.registry).parent / "requirements" if args.registry else SHARD_DIR)
        except RegistryError as exc:
            print("shard error: %s" % exc)
            return 2
        print("valid: %d parts, %d engines, %d streams, %d batches, %d ladder levels; %d atomic requirements"
              % (len(reg.parts), len(reg.engines), len(reg.streams), len(reg.queue), len(reg.ladder), len(reqs)))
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
        for b in reg.queue:
            print("%-9s %-13s %s" % (b["id"], b["state"], b["objective"]))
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
    elif cmd == "coverage":
        try:
            reqs = load_requirement_shards(Path(args.registry).parent / "requirements" if args.registry else SHARD_DIR)
        except RegistryError as exc:
            print("shard error: %s" % exc)
            return 2
        cov = reg.coverage(reqs)
        print("known atomic requirements: %d" % cov["known_atomic_requirements"])
        print("audited requirements: %d" % cov["audited_requirements"])
        print("verified implementations: %d (fraction: %s)"
              % (cov["verified_implementation_count"], cov["verified_implementation_fraction"]))
        print("actual implementation coverage: %s" % cov["actual_implementation_coverage"])
    else:
        try:
            reqs = load_requirement_shards(Path(args.registry).parent / "requirements" if args.registry else SHARD_DIR)
        except RegistryError as exc:
            print("shard error: %s" % exc)
            return 2
        cov = reg.coverage(reqs)
        print("schema: %s" % reg.schema)
        print("status: %s" % reg.status)
        print("parts: %d drafted / %d (%.1f%% conceptual)"
              % (cov["parts_drafted"], cov["parts_total"], 100 * cov["conceptual_drafted_fraction"]))
        print("conceptual sections reported: %d" % cov["conceptual_sections_reported"])
        print("engines: %d (%d partial, %d proposed)" % (cov["engines_total"], cov["engines_partial"], cov["engines_proposed"]))
        print("streams: %d  ladder levels: %d" % (cov["streams_total"], cov["ladder_levels"]))
        print("batches: %d (%d complete)" % (cov["batches_total"], cov["batches_complete"]))
        print("verified implementation fraction: %s" % (cov["verified_implementation_fraction"],))
        print("actual implementation coverage: %s" % cov["actual_implementation_coverage"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
