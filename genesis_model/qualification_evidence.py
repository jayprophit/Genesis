"""Stdlib fail-closed binding of tiny model qualification reports to checkpoint bytes.

This validates recorded evidence and provenance, not independent model quality.
The hosted training and inference jobs must actually execute separately.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

CHECKPOINT = Path("qualification-artifacts/tiny-genesis/genesis.pt")
ARTIFACTS = CHECKPOINT.parent.parent


class EvidenceError(ValueError):
    pass


def _require(condition, message):
    if not condition:
        raise EvidenceError(message)


def _reject_constant(value):
    raise ValueError("non-finite JSON constant: " + value)


def _report(root, name):
    path = Path(root) / ARTIFACTS / name
    try:
        value = json.loads(path.read_text(encoding="utf-8"),
                           parse_constant=_reject_constant)
    except (OSError, UnicodeError, ValueError) as exc:
        raise EvidenceError("missing or malformed qualification report: " + name) from exc
    _require(isinstance(value, dict), "qualification report not an object")
    return value


def _positive_int(value):
    return type(value) is int and value > 0


def _finite(value, minimum=0):
    return type(value) in (int, float) and math.isfinite(value) and value >= minimum


def checkpoint_sha256(root):
    path = Path(root) / CHECKPOINT
    try:
        _require(path.is_file() and not path.is_symlink()
                 and path.resolve().is_relative_to(Path(root).resolve()),
                 "checkpoint missing or not a contained regular file")
        digest = hashlib.sha256()
        with path.open("rb") as file:
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest(), path.stat().st_size
    except OSError as exc:
        raise EvidenceError("checkpoint unavailable") from exc


def validate_training(root):
    report = _report(root, "train-report.json")
    _require(report.get("schema") == "genesis.model-qualification-train/v1", "unexpected train schema")
    _require(report.get("checkpoint") == CHECKPOINT.as_posix(), "unexpected checkpoint path")
    digest, size = checkpoint_sha256(root)
    _require(size > 0 and report.get("checkpoint_sha256") == digest
             and _positive_int(report.get("checkpoint_size_bytes"))
             and report["checkpoint_size_bytes"] == size, "train checkpoint digest or size mismatch")
    steps, requested, tokens = report.get("steps"), report.get("requested_steps"), report.get("tokens_seen")
    _require(_positive_int(steps) and _positive_int(requested) and steps == requested
             and _positive_int(tokens), "training incomplete or token evidence missing")
    manifest, inspected = report.get("manifest"), report.get("inspect")
    _require(isinstance(manifest, dict) and isinstance(inspected, dict)
             and manifest.get("timed_out") is False
             and type(manifest.get("steps")) is int and manifest["steps"] == steps
             and type(manifest.get("tokens_seen")) is int and manifest["tokens_seen"] == tokens,
             "training manifest incomplete or mismatched")
    meta = inspected.get("meta")
    _require(isinstance(meta, dict) and _positive_int(inspected.get("parameters"))
             and type(inspected.get("format_version")) is int and inspected["format_version"] > 0
             and type(meta.get("steps")) is int and meta["steps"] == steps
             and type(meta.get("tokens_seen")) is int and meta["tokens_seen"] == tokens,
             "checkpoint inspection metadata mismatch")
    return report


def validate_inference(root):
    train = validate_training(root)
    infer = _report(root, "infer-report.json")
    _require(infer.get("schema") == "genesis.model-qualification-inference/v2", "unexpected inference schema")
    digest = train["checkpoint_sha256"]
    _require(infer.get("checkpoint_sha256_expected_from_train") == digest
             and infer.get("checkpoint_sha256_observed") == digest, "inference checkpoint digest mismatch")
    for key, expected in (("parameters", train["inspect"]["parameters"]),
                          ("format_version", train["inspect"]["format_version"]),
                          ("meta_steps", train["steps"]), ("meta_tokens_seen", train["tokens_seen"])):
        _require(type(infer.get(key)) is int and infer[key] == expected, "inference metadata mismatch: " + key)
    _require(infer.get("runtime_demo_verified") is True, "runtime demonstration did not verify")
    _require(all(isinstance(infer.get(key), str) and bool(infer[key])
                 for key in ("completion", "completion_greedy")), "inference output missing")
    _require(all(_finite(infer.get(key)) for key in
                 ("generation_seconds", "generation_greedy_seconds")), "invalid inference timing")
    _require(infer.get("evaluation_classification") == "TRAINING_CORPUS_SMOKE_NOT_HELDOUT"
             and "heldout_perplexity" not in infer, "invalid evaluation classification")
    metric = infer.get("training_corpus_probe_perplexity")
    _require(isinstance(metric, dict) and _positive_int(metric.get("scored_tokens"))
             and _finite(metric.get("loss")) and _finite(metric.get("perplexity"), 1),
             "invalid training corpus smoke metric")
    return infer


def main():
    try:
        infer = validate_inference(Path.cwd())
    except EvidenceError as exc:
        raise SystemExit("qualification evidence rejected: " + str(exc)) from exc
    print(json.dumps({"schema": "genesis.model-qualification-evidence-gate/v1",
                      "status": "evidence_bound", "checkpoint_sha256": infer["checkpoint_sha256_observed"],
                      "scope": "recorded tiny-checkpoint training/inference evidence, not independent quality acceptance"},
                     sort_keys=True))


if __name__ == "__main__":
    main()
