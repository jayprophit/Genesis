# BATCH-02C/D pending-findings patch instructions — genesis_model/capability_registry.py

Authoritative baseline: main @ fa47f02 (for this file, unchanged since 77be418 except Kai's F013 normalisation in e19271d).
Apply as exact-anchor replacements, in this order. Each anchor is unique in the published file.
After applying: `python3 -m unittest tests.test_crosswalk tests.test_capability_registry tests.test_registry_server tests.test_registry_server_http`.

## F011 — verified must be a subset of audited; fraction can never exceed 100%

Anchor A (in `coverage()`):
```python
        verified = sum(1 for r in reqs if r.get("ladder_state") in
                       ("INDEPENDENTLY_VERIFIED", "PRODUCTION_QUALIFIED"))
        audited = sum(1 for r in reqs if r.get("audited") is True)
```
Replace with:
```python
        def _is_audited(r):
            return r.get("audited") is True
        verified = sum(1 for r in reqs if _is_audited(r) and r.get("ladder_state") in
                       ("INDEPENDENTLY_VERIFIED", "PRODUCTION_QUALIFIED"))
        audited = sum(1 for r in reqs if _is_audited(r))
        verified = min(verified, audited)
```

## F012 + F013 — revised queue ordering, prerequisites, objective normalisation

Anchor B (in `_merge_queue()`):
```python
            if b["id"] in merged:
                merged[b["id"]].update({k: v for k, v in b.items() if k != "id"})
            else:
                merged[b["id"]] = dict(b)
        order = [b["id"] for b in base]
        order += [b["id"] for b in (revised or []) if b["id"] not in order]
        return [merged[i] for i in order]
```
Replace with:
```python
            rec = dict(b)
            if not rec.get("objective"):
                rec["objective"] = rec.get("note") or rec.get("id")
            if rec["id"] in merged:
                merged[rec["id"]].update({k: v for k, v in rec.items() if k != "id"})
            else:
                merged[rec["id"]] = rec
        order = [b["id"] for b in (revised or [])]          # revised order wins (F012)
        order += [b["id"] for b in base if b["id"] not in order]
        seen, out = set(), []
        for bid in order:
            rec = merged[bid]
            for pre in rec.get("prerequisites", []):
                if pre not in seen:
                    raise RegistryError("batch %s prerequisite %s not earlier in queue" % (bid, pre))
            seen.add(bid)
            out.append(rec)
        return out
```
Also in `__init__`/`_validate`, after `self.queue = self._merge_queue(...)`, no change needed; `batches_by_state`/`next_batch` already read `self.queue`.

## F014 — `validate` must also validate requirement shards

Anchor C:
```python
    if cmd == "validate":
        print("valid: %d parts, %d engines, %d streams, %d batches, %d ladder levels"
              % (len(reg.parts), len(reg.engines), len(reg.streams), len(reg.queue), len(reg.ladder)))
```
Replace with:
```python
    if cmd == "validate":
        try:
            shard_reqs = load_requirement_shards(shard_dir())
        except RegistryError as exc:
            print("shard invalid: %s" % exc)
            return 3
        print("valid: %d parts, %d engines, %d streams, %d batches, %d ladder levels, %d requirements"
              % (len(reg.parts), len(reg.engines), len(reg.streams), len(reg.queue), len(reg.ladder),
                 len(shard_reqs)))
```

## F017 — shard directory relative to the selected registry; F022 — stats == coverage

Anchor D (top of `main()` after `reg = CapabilityRegistry.load(...)`):
```python
    cmd = args.cmd or "stats"
```
Insert before it:
```python
    def shard_dir():
        base = Path(args.registry) if args.registry else DEFAULT_PATH
        return base.parent / "requirements"
```
and in the `coverage` branch replace `load_requirement_shards()` with `load_requirement_shards(shard_dir())`.

Anchor E (the final `else:` stats block) — replace
```python
        cov = reg.coverage()
```
with
```python
        try:
            _reqs = load_requirement_shards(shard_dir())
        except RegistryError as exc:
            print("shard error: %s" % exc)
            return 2
        cov = reg.coverage(_reqs)
```
and add after the last `print("actual implementation coverage: ...")` line:
```python
        print("known atomic requirements: %d (engineering %d, research-only %d)"
              % (cov["known_atomic_requirements"],
                 cov.get("engineering_requirements", cov["known_atomic_requirements"]),
                 cov.get("research_only_requirements", 0)))
```

## F019 — separate research-only from engineering denominators (in `coverage()`)

Anchor F (return dict of `coverage()`), insert before `"note":`:
```python
            "engineering_requirements": sum(1 for r in reqs if r.get("req_type") != "research"),
            "research_only_requirements": sum(1 for r in reqs if r.get("req_type") == "research"),
```
(The dashboard's local split in `registry_server._snapshot()` can then be deleted; keys stay present either way.)

## F021 — verification maturity requires a validated evidence reference

Anchor G (inside the `for r in reqs` loop of `_validate` — add after the `fidelity_target` check in `CapabilityRegistry._validate`, or in `validate_shard()` after the ladder check):
```python
        if r["ladder_state"] in ("INDEPENDENTLY_VERIFIED", "PRODUCTION_QUALIFIED"):
            ref = r.get("verification_ref")
            if not (isinstance(ref, dict) and ref.get("evidence_id") and ref.get("commit")
                    and ref.get("independent") is True and ref.get("result") == "pass"):
                raise RegistryError("requirement %s claims %s without a valid independent "
                                    "verification_ref" % (r["req_id"], r["ladder_state"]))
```

## Regression tests to add (tests/test_capability_registry.py)

1. `verified subset`: reqs with `ladder_state=INDEPENDENTLY_VERIFIED`, `audited` absent → count 0, fraction None; with `audited=True` on 1 of 2 → 1, fraction 1.0; fraction never > 1.0.
2. `revised ordering`: `batch_queue_revised` order is preserved even when ids exist in base; duplicate id in revised raises; prerequisite after dependent raises.
3. `objective normalisation`: revised record with only `note` gets `objective == note`.
4. `validate covers shards`: `main(["--registry", reg_path, "validate"])` returns 3 when a shard is corrupted (use tmp dir with `requirements/shard-x.json`).
5. `custom registry path`: `--registry` in tmp dir with its own `requirements/` → `coverage` uses that dir, not the repo default.
6. `stats == coverage`: both report the same `known_atomic_requirements`.
7. `engineering/research split`: 2 engineering + 1 research → `engineering_requirements == 2`, `research_only_requirements == 1`.
8. `F021`: claim of INDEPENDENTLY_VERIFIED with missing/incomplete `verification_ref` raises; complete one passes.

## Not in this patch

F015 (content digests for every shard — needs the captured source text hashed once per section), F016 (dependency-cycle/existence validation across shards), F018 (manifest + interrupted-publication recovery), F020 (atomic multi-file publication via blobs→tree→commit→ref) — each is a separate small patch; F018/F020 belong in a new `scripts/atomic_publish.py`.
