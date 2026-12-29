# Genesis local graph recall integrity

## Scope and defect reproduction

Base: canonical Genesis `c425130b298a08cce4096acdf089b4bd8da10ff8`. The original
feature-hash retrieval code returned its mutable internal record from
`add()` and exposed its internal records dictionary. The advertised one-hop
expansion modified seed scores in place, allowing an earlier seed to create a
later seed and promote a second-hop unrelated record. Its per-link cap still
permitted unbounded cumulative graph boosts. Nonfinite and boolean inputs
could bypass typed validation, and the runtime could insert into its durable
layered memory before invalid graph metadata failed or persisted malformed
graph state. Generated graph identifiers also failed to advance consistently
and could be reused after removing the highest surviving record.

All eight new regression methods were executed against the exact base versions
of the affected modules: failures in all eight (16 assertion failures and two
errors across subtests). The tests use synthetic text, links and disposable
local storage, not private user data.

## Bounded change

- Detached `add()` receipts and `records` snapshots do not mutate stored
  text, tokens, vectors, tags, importance or links.
- Validate UTF-8 text, nonempty identifiers/tags/relations, integer vector
  dimension 4–4096, positive integer result count, finite importance and
  finite normalized weights. Unsupported input fails before graph mutation.
- Freeze the original score table; expand only from scores strictly above
  0.15, count the same neighbour once per seed, and cap the **total** graph
  boost per result at 0.2. Sort by score and ID. The score is a retrieval
  heuristic, not a probability, truth assessment or access decision.
- Prevalidate runtime graph metadata before the durable layered insert. On a
  deduplicated observation, graph content and importance follow the retained
  layered record, not the caller's replacement confidence.
- Persist graph ID sequence highwater in the existing graph snapshot. Legacy
  snapshots without this field infer the highwater from retained IDs.
  Generated sequence IDs survive local close/reopen without reusing a
  deleted latest ID; explicit sequence IDs in the reserved `g-<ASCII digits>` namespace must be
  positive, at most 12 digits, and cannot move the sequence backwards.
  Malformed highwater or graph structure fails closed. This is a single
  trusted runtime instance and local single-file save, not a cross-file
  transaction, multi-process coordination, authenticated data store or
  host-loss recovery. Older runtimes must not overwrite the upgraded snapshot.

## Evidence boundaries

Existing requirements `GEN-REQ-0052-02` (retrieval indexes),
`GEN-REQ-0052-03` (associated recall), and `GEN-REQ-0062-08` (state recovery)
retain their original IDs and PARTIAL / TESTED scope; only exact local
citations are strengthened. No new requirement is accepted, counted as a
complete implementation, or attributed to independent review. The 123 atomic
Genesis requirements and separate original programme inventory are preserved.

Reproduce:
```sh
python -m unittest tests.test_hybrid_memory tests.test_runtime_integration tests.test_identity_continuity -v
python -m genesis_model.capability_registry validate
python scripts/qualify_cognitive_integrity.py
python scripts/qualify_identity_continuity.py
```

The full stdlib registry CI command passed 114 tests locally; local cognitive
qualification passed 33/33 exact citations for 25 partial requirements and
identity/temporal qualification passed 20/20 exact citations for nine partial
requirements. The targeted runtime suite passed 30 tests with one explicit
skip (Torch unavailable; no trained inference claimed). Hosted artifact
reports bind the checked-out source revision and file digests; local training,
device, production graph scale, held-out semantic recall, permission filtering
and independent acceptance are not qualified by this change.
