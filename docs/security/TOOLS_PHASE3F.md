# Phase 3F: confined search and regression integrity

Development branch: `security/tools-phase3c`. Parent checkpoint:
`06af56a1a87933dc67d5ca51dfb15c56b4a63bb8`.

## Source provenance

- Historical original tools blob: `13e0a09aa98f976eb92e46ff0f235ee0e9276a96`.
- Preserved Phase 3C blob: `48e858df0f3ef5b07f3f730d80593ffe8e533b91`.
- Phase 3F tools blob: `1cdfd30f19ebffa01be4ceab7cce08ef1b7d895b`.
- Phase 3F SHA-256: `200e5850e88d2f75f3fba49c8b0b39da30a2209306f1ef4cb422bd5274750e18`.

Phase 3C reports, technical documentation and both historical patches are retained
unchanged. The original source remains in Git history and unchanged main. The
complete Phase 3C-to-3F source diff is `docs/security/tools-phase3f.patch`.

## Exact filesystem policy

`search_files()` no longer delegates recursive descent to `Path.rglob()`.
It explicitly resolves each discovered entry through `ToolContext` before its
explicit target stat, result exposure or scheduling descent. Outside targets,
broken links, loops, resolution failures and non-regular files are omitted.
Ordinary confined directories are traversed; directory aliases (including valid
internal directory symlinks) are not automatically followed. A valid internal
directory alias may still be an explicitly supplied search root. Internal file
links remain searchable under their workspace alias names. The canonical search
root determines returned relative paths, as before.

This retains rglob's intended no-directory-symlink-recursion behavior and avoids
relying on platform-specific implicit traversal. Windows junction/reparse-point
behavior still requires real-device verification. The policy is verified only
for static disposable fixtures on the recorded runtime, not all filesystems.
Path resolution itself can consult filesystem metadata while resolving links;
the tests prove confinement before the handler's explicit stat/enumeration, not
an OS-level sandbox or complete absence of resolver filesystem operations.

The public result remains `{"matches": ["relative/path", ...]}`. Pattern matching
remains basename-based `fnmatch.fnmatch`, including its platform case behavior.
The public schema is unchanged (required pattern, optional path, no public limit
argument); the existing default result cap remains 50. Ordering is not a stable
API guarantee. Missing/non-directory roots now return `not_a_directory`; caught
root resolution/enumeration errors return `path_unavailable` rather than an empty
success or generic handler error. Inaccessible nested entries produce partial
results without per-entry warnings. Static outside roots remain denied.

Directory listing behavior and its 200-entry output cap are unchanged by 3F.
The expanded suite tests actual truncation with 205 harmless entries.
No filesystem permissions are granted or modified by this change. TOCTOU and
symlink-swap races are NOT solved; do not use the registry as a hostile-code sandbox.

## Exact supported schema subset

This is a closed Genesis subset, not full JSON Schema. Every schema node requires
one explicit type: object, array, string, integer, number or boolean.

- All types: nonempty `enum` containing finite JSON values; `title` and
  `description` are string annotations only. Enum comparison distinguishes
  booleans from numbers recursively and treats equal numeric values as equal.
- Object: `properties` maps string names to schemas; `required` is a unique list
  of declared property names; `additionalProperties` is boolean only, default true.
  Declared present properties are recursively checked. Permitted extra properties
  are still checked for finite JSON values.
- Array: optional `items` is a single schema, applied recursively. Without items,
  elements remain constrained to finite JSON values and the nesting bound.
- Integer/number: optional finite numeric `minimum`, `maximum`,
  `exclusiveMinimum`, `exclusiveMaximum`. Exclusive bounds are numeric, not legacy
  boolean draft semantics. Inclusive equality passes; exclusive equality fails.
- Integers include integral floats without coercion. Booleans are never numbers.
  Input values must use finite JSON-compatible values and string object keys.
- Schema and input recursion are bounded at depth 32, counting their roots at 0.
  Cyclic/deeper schemas and data are refused. Schema width, collection lengths,
  numeric magnitude and total computational work are not comprehensively bounded.
- Unknown keywords, missing/union types, schema-valued additionalProperties,
  unsupported shapes/annotations and non-finite bounds fail `unsupported_schema`
  before handler execution, including absent optional property schemas.
  Invalid data under supported schemas fails `invalid_arguments`.
- There is no explicit null schema type. Null can occur in otherwise unconstrained
  JSON extras/items or enum data. Full JSON Schema references, combinators,
  pattern/format/string-length/array-length constraints are not implemented and
  must not be silently accepted.

## Approval and trust boundaries

`requires_approval=True` OR `risk == "high"` independently requires an affirmative
host approver. Missing/refusing approvers deny execution. Low/medium risk without
the flag retains the existing no-approval policy. Writes and HTTP remain high-risk
and approval-gated; HTTP also needs explicit network enablement. Network remains
off by default. Model proposals do not grant permission.

Approvers, schemas, contexts and handlers are trusted in-process Python objects.
Arguments are validated before approval, but callbacks are not isolated or frozen.
Direct handler calls do not pass registry approval gates. Agent Bridge transport
or a signed external message must never be treated as execution authorization.
The registry returns structured results; callers own durable audit persistence.
Malformed proposals are ignored by the parser; explicit agent format-error
handling is separate work, not an existing parser guarantee.

## Reproduce and interpret the evidence

From the repository root, with standard-library Python:

```sh
python3 -B tests/security/run_tools_security.py --report results-normal.json
python3 -O -B tests/security/run_tools_security.py --report results-optimized.json
python3 -B tests/security/run_tools_security.py --mode integrity
python3 -O -B tests/security/run_tools_security.py --mode behavior
```

Default `all` separately reports source attestation and behavior. `integrity`
checks only the manifest, running zero behavioral cases. `behavior` explicitly
marks attestation NOT RUN but still verifies source immutability; it is not a
replacement for default verification before acceptance.

The reviewed expected source SHA and SHA-256 are centralized in
`tests/security/checkpoint.json`. Tests never update or automatically accept a
changed source hash. A deliberate source change needs a reviewed manifest update.
Checkpoint checks, no-network invariants and parent-package checks use ordinary
conditional raises, not optimizable assert statements. The wrong-source and
require(False) sentinel cases pass in both normal and optimized execution.

All original 144 behavioral expectations are retained. Their test helper bodies
are unchanged; infrastructure asserts were converted to always-active require
calls. Added checks cover search boundaries, actual output limits, independent
approval arms, injection, disabled/unknown tools and malformed proposals.
The report retains sanitized failure details and actual runtime metadata.
Scoped LF attributes prevent unintended source-hash changes from checkout EOLs.

Actual CPython 3.14.7 / iPadOS results:

| Suite | Normal PASS | -O PASS |
| --- | ---: | ---: |
| Existing regressions | 39 | 39 |
| Existing focused | 81 | 81 |
| Existing listing | 24 | 24 |
| Added search/policy/integrity | 42 | 42 |
| Total | 186 | 186 |

Both runs: 0 FAIL, 0 BLOCKED, 0 NOT RUN behavioral cases; source attestation PASS;
all 16 preservation checks PASS; all 51 focused rejection probes have zero handler
violations; guarded network attempts 0. Integrity-only and explicit behavior-only
modes were also exercised. These are 186 checks executed in two modes, not 372
independent guarantees. See the two sanitized `reports/security/tools-phase3f-*.json`
files for full per-case observations and execution metadata.

Real disposable links, loops, nested directories and output caps were exercised.
Permission/disappearance/resolution errors used labeled fault injection; actual
OS permission enforcement remains untested. There were no live HTTP/SSRF requests,
resource-exhaustion attacks, filesystem race exploitation or neural model training.
This is not the full project suite, cross-platform certification or production readiness.

## Explicit remaining backlog

- SSRF, DNS/private-address policy and redirect revalidation.
- Filesystem TOCTOU, symlink races, hardlinks/mounts, Windows reparse points.
- Arithmetic, parser, traversal, input/output and memory/time budgets; 50/200 output
  caps do not bound the amount of traversal or directory enumeration work.
- Durable audit logging, correlation IDs and safe generic error reporting.
- Agent identity, approval binding and execution authorization across boundaries.
- Aetherius Bridge's asserted authorization and platform-specific import behavior.
- HTTP server authentication and CORS restrictions before remote exposure.
- Linux, Windows, macOS, ARM/Raspberry Pi and Android/mobile verification and CI.
- Container isolation, optional Hermes integration and optional Nostr transport.
  None was implemented, deployed or contacted during this phase.

Next: independently review the source/test diff, then obtain actual cross-platform
CI evidence. Keep main unchanged until separately authorized and reviewed.
