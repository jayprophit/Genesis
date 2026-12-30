# Registry operations runbook (2026-12-30)

Operational notes for the Genesis master requirements & capability registry.
Read this before editing `registry/` or `genesis_model/capability_registry.py`.

## Manual workflows (why they exist)

The registry is edited both from a phone (API-only, no shell network) and from
developer machines. When a change has to be executed on real Linux, it is done
through manual `workflow_dispatch` workflows. They are read-mostly and idempotent:

| Workflow | Purpose | Writes? |
|---|---|---|
| `genesis-shard-integrity-ci.yml` | tests `shard_integrity` + `transcript_to_sft`; `check` on `registry/requirements`; manifest preview | no |
| `genesis-registry-ci.yml` | full registry test selection + CLI smoke + qualification artifacts | no |
| `genesis-diagnostics.yml` | scans registry JSON for stray characters (`@`), prints `impl_status` counts, reruns failing suites | no |
| `genesis-repair-registry-char.yml` | repairs `UNKNOWN_UN@UDITED` -> `UNKNOWN_UNAUDITED` in `shard-0009` (one-shot, no-op now) | yes (push) |
| `genesis-ops-resolve-findings.yml` | writes `registry/requirements/manifest.json`, applies F012/F021/F022 anchors, runs full suite, pushes only if green | yes (push) |

## Known platform caveat: bot pushes do not trigger CI

A push made with the workflow `GITHUB_TOKEN` (i.e. from inside Actions) does
**not** start new workflow runs. After a bot push, dispatch the checks explicitly
(`POST /repos/jayprophit/Genesis/actions/workflows/<file>/dispatches`, `ref: main`)
and read the run through `GET /repos/jayprophit/Genesis/commits/<sha>/check-runs`.
An empty check-run list is not a pass.

## Data integrity incident (resolved 2026-12-30)

`registry/requirements/shard-0009.json` had one corrupted character
(`GEN-REQ-0048-13` `impl_status: "UNKNOWN_UN@UDITED"`), which made
`capability_registry validate` fail and every registry server route return 500.
Cause: hand-transcribed base64 during publication. Rule now:

* never hand-edit base64; only paste encoder output verbatim;
* compare the returned blob sha with `git hash-object` of the local file;
* after any data change run `python scripts/shard_integrity.py check registry/requirements`.

## F015 digest convention (already present in some shards)

Shards recovered by the independent reviewer carry a top-level
`source.content_digest` in the form `"sha256:<hex>"` and a `source.digest_note`
(for example "not republished"). `tests/test_cognitive_registry.py` pins the
digests of the shards for sections 51, 52 and 53. Any further shard digest work
must reuse the same convention rather than inventing a second one.

## Verification boundary

`verified_implementation_fraction` stays `None` and
`actual_implementation_coverage` stays `UNKNOWN_UNAUDITED` until a real audit
records a `verification_ref` (evidence id, commit, independent: true, result:
pass). CI success is not acceptance.
