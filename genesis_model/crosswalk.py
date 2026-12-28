"""Human-Brain/Body -> Genesis neurocognitive crosswalk registry (stdlib only).

Reads ``registry/NEUROCOGNITIVE_CROSSWALK.json`` (built by
``scripts/build_crosswalk_registry.py`` from the absorbed conversation
"Chinese Robotics Platforms", 2026-12-28) and exposes validation, lookup and
coverage reporting.

Everything in the registry is a PROPOSAL: a mapping entry never claims that the
counterpart exists, is implemented or is verified. ``implementation_status``
is ``NOT_IMPLEMENTED`` unless a future audit records evidence.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "registry" / "NEUROCOGNITIVE_CROSSWALK.json"
REQUIRED_FIELDS = (
    "bio_id", "layer", "human_component", "biological_function",
    "genesis_counterpart", "ai_technology", "fidelity_target",
    "mapping_class", "implementation_status", "evidence_level", "source",
)


class CrosswalkError(ValueError):
    """Raised when the registry is malformed."""


@dataclass(frozen=True)
class Entry:
    bio_id: str
    layer: str
    human_component: str
    biological_function: str
    genesis_counterpart: str
    ai_technology: str
    fidelity_target: str
    mapping_class: str
    implementation_status: str
    evidence_level: str
    source: str

    @classmethod
    def from_dict(cls, raw: dict) -> "Entry":
        if not isinstance(raw, dict):
            raise CrosswalkError("entry must be an object")
        missing = [f for f in REQUIRED_FIELDS if f not in raw]
        if missing:
            raise CrosswalkError("entry missing fields: %s" % ", ".join(missing))
        values = {f: raw[f] for f in REQUIRED_FIELDS}
        for key, val in values.items():
            if not isinstance(val, str) or not val.strip():
                raise CrosswalkError("field %r must be a non-empty string" % key)
        return cls(**values)

    def as_dict(self) -> dict:
        return {f: getattr(self, f) for f in REQUIRED_FIELDS}


class Crosswalk:
    """In-memory view of the crosswalk registry."""

    def __init__(self, data: dict):
        if not isinstance(data, dict) or data.get("schema") != "genesis.neurocognitive-crosswalk/v1":
            raise CrosswalkError("unsupported registry schema")
        self.schema = data["schema"]
        self.status = data.get("status", "")
        self.evidence_levels = dict(data.get("evidence_levels", {}))
        self.mapping_classes = list(data.get("mapping_classes", []))
        self.fidelity_levels = dict(data.get("fidelity_levels", {}))
        self.entries: list[Entry] = [Entry.from_dict(e) for e in data.get("entries", [])]
        if not self.entries:
            raise CrosswalkError("registry has no entries")
        ids = [e.bio_id for e in self.entries]
        if len(set(ids)) != len(ids):
            raise CrosswalkError("duplicate bio_id in registry")
        valid_classes = set(self.mapping_classes)
        for e in self.entries:
            if e.mapping_class not in valid_classes:
                raise CrosswalkError("unknown mapping_class %r" % e.mapping_class)
            if e.evidence_level not in self.evidence_levels:
                raise CrosswalkError("unknown evidence_level %r" % e.evidence_level)
            fam = e.fidelity_target.split("-")[0]
            allowed = {lv.split()[0] for lv in self.fidelity_levels.get("brain", [])} | \
                      {lv.split()[0] for lv in self.fidelity_levels.get("body", [])}
            if fam not in allowed:
                raise CrosswalkError("unknown fidelity_target %r" % e.fidelity_target)

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Crosswalk":
        p = Path(path) if path is not None else DEFAULT_PATH
        try:
            data = json.loads(p.read_text())
        except FileNotFoundError as exc:
            raise CrosswalkError("registry not found: %s" % p) from exc
        except json.JSONDecodeError as exc:
            raise CrosswalkError("registry is not valid JSON: %s" % exc) from exc
        return cls(data)

    def get(self, bio_id: str) -> Entry:
        for e in self.entries:
            if e.bio_id == bio_id:
                return e
        raise KeyError(bio_id)

    def layers(self) -> list[str]:
        return sorted({e.layer for e in self.entries})

    def by_layer(self, layer: str) -> list[Entry]:
        return [e for e in self.entries if e.layer == layer]

    def find(self, text: str) -> list[Entry]:
        needle = text.strip().lower()
        if not needle:
            return []
        return [e for e in self.entries
                if needle in e.human_component.lower()
                or needle in e.genesis_counterpart.lower()
                or needle in e.ai_technology.lower()]

    def by_counterpart(self, genesis_counterpart: str) -> list[Entry]:
        want = genesis_counterpart.strip().lower()
        return [e for e in self.entries if e.genesis_counterpart.lower() == want]

    def by_technology(self, technology: str) -> list[Entry]:
        want = technology.strip().lower()
        return [e for e in self.entries if want in e.ai_technology.lower()]

    def coverage(self) -> dict:
        total = len(self.entries)
        by_layer: dict[str, int] = {}
        by_class: dict[str, int] = {}
        by_status: dict[str, int] = {}
        implemented = 0
        for e in self.entries:
            by_layer[e.layer] = by_layer.get(e.layer, 0) + 1
            by_class[e.mapping_class] = by_class.get(e.mapping_class, 0) + 1
            by_status[e.implementation_status] = by_status.get(e.implementation_status, 0) + 1
            if e.implementation_status not in ("NOT_IMPLEMENTED", "UNMAPPED"):
                implemented += 1
        return {
            "total": total,
            "layers": dict(sorted(by_layer.items())),
            "classes": dict(sorted(by_class.items())),
            "statuses": dict(sorted(by_status.items())),
            "implemented_entries": implemented,
            "mapped_fraction": 1.0,
            "implemented_fraction": round(implemented / total, 4) if total else 0.0,
            "note": "proposal registry; mapped_fraction counts entries recorded here, "
                    "not coverage of human biology",
        }

    def unmapped(self) -> list[Entry]:
        return [e for e in self.entries
                if e.mapping_class == "Unmapped" or e.implementation_status == "UNMAPPED"]


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="genesis-model crosswalk",
                                     description="Query the Human-Brain/Body -> Genesis crosswalk registry")
    parser.add_argument("--registry", default=None)
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("stats", help="print coverage statistics")
    q = sub.add_parser("find", help="search human component, counterpart or technology")
    q.add_argument("text")
    layer = sub.add_parser("layer", help="list entries in one layer")
    layer.add_argument("name")
    sub.add_parser("validate", help="validate the registry")
    args = parser.parse_args(argv)

    try:
        cw = Crosswalk.load(args.registry)
    except CrosswalkError as exc:
        print("crosswalk error: %s" % exc)
        return 2

    cmd = args.cmd or "stats"
    if cmd == "stats":
        cov = cw.coverage()
        print("schema: %s" % cw.schema)
        print("status: %s" % cw.status)
        print("entries: %d" % cov["total"])
        print("layers: %d" % len(cov["layers"]))
        for name, n in cov["layers"].items():
            print("  %-28s %3d" % (name, n))
        print("mapped: %.4f  implemented: %.4f" % (cov["mapped_fraction"], cov["implemented_fraction"]))
    elif cmd == "find":
        hits = cw.find(args.text)
        for e in hits:
            print("%s | %s -> %s | %s" % (e.bio_id, e.human_component, e.genesis_counterpart, e.ai_technology))
        print("%d hit(s)" % len(hits))
    elif cmd == "layer":
        rows = cw.by_layer(args.name)
        if not rows:
            print("no entries in layer %r" % args.name)
            print("layers: %s" % ", ".join(cw.layers()))
            return 1
        for e in rows:
            print("%s | %s -> %s" % (e.bio_id, e.human_component, e.genesis_counterpart))
    elif cmd == "validate":
        print("valid: %d entries, %d layers" % (len(cw.entries), len(cw.layers())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
