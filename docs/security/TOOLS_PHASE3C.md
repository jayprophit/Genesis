# Native tools security checkpoint: Phase 3C

## Scope and provenance

Development checkpoint for `jayprophit/Genesis`, branch `security/tools-phase3c`.
This is not a merge, deployment, production-readiness claim or security certification.

Base `main` commit: `f8484cb9afcedded805eca3d7d12c03352b1a21c`.

| Source | Git blob SHA |
| --- | --- |
| Original `genesis_model/tools.py` | `13e0a09aa98f976eb92e46ff0f235ee0e9276a96` |
| Phase 3B candidate | `3fe530c7daebef0e00fe2de2407a591b3d8ac191` |
| Final Phase 3C candidate | `48e858df0f3ef5b07f3f730d80593ffe8e533b91` |

Final source SHA-256: `6f00cff3b8084b70f4a466e4b7039f59f18b0b352b127cd5383db634bb31a436`.
The final source is 21,292 bytes and is preserved byte-for-byte, including the
inherited Phase 3A draft comments. Those comments are historical: the isolated
candidate has since been executed; no production patch has been applied.
The original remains recoverable from the parent commit and unchanged `main`.

## Changes

- Recursive argument validation, JSON boolean/number separation, numeric bounds
  and JSON-aware enum comparisons.
- An explicit fail-closed schema subset; unsupported schemas return
  `unsupported_schema`, invalid arguments return `invalid_arguments`.
- Finite JSON inputs and bounded schema/data nesting.
- Confined directory listings omit outside, broken, inaccessible and
  non-file/non-directory targets; valid internal links remain supported.
- `list_dir` alone changed between Phase 3B and Phase 3C. It classifies targets
  from one successful `stat()` result and maps caught directory resolution or
  enumeration failures to `path_unavailable`.

## Reproduce without model dependencies

From the repository root, using a compatible Python interpreter:

```sh
python3 -B tests/security/run_tools_security.py
```

Optional sanitized report (explicit caller-selected destination):

```sh
python3 -B tests/security/run_tools_security.py --report results.json
```

These standalone standard-library scripts bypass the PyTorch-dependent package
initializer and pytest/conftest. They use disposable, auto-cleaned fixtures;
there are no live tool-network requests. The source hash is intentionally pinned
to this checkpoint; future source changes require a reviewed pin update.

The existing 39 regression assertions, 81 focused cases and 24 listing checks
were retained. Portability adaptations concern repository-relative source
lookup, temporary storage, removal of the original-version comparison run and
sanitized reporting, not relaxed expectations. Historical test labels may refer
to an "original source"; the integrity assertion checks the source under test.

## Actual evidence

Original isolated Phase 3C and the repository-ready harness rerun both returned:

| Suite | PASS | FAIL | BLOCKED | NOT RUN |
| --- | ---: | ---: | ---: | ---: |
| Regression | 39 | 0 | 0 | 0 |
| Focused | 81 | 0 | 0 | 0 |
| Listing | 24 | 0 | 0 | 0 |
| Total | 144 | 0 | 0 | 0 |

All 16 preservation checks passed. All 51 focused rejection probes had zero
handler calls; the additional invalid-before-approval check also passed.
Runtime: Python 3.14.7 in Pi on iPad. See
`reports/security/tools-phase3c.json` for sanitized per-check statuses.
Only this runtime was tested. Permission failures were injected deterministically;
actual OS permission enforcement was not tested. Real disposable symlinks,
broken links and loops were tested. This is not the full model test suite.

## Validator contract and compatibility

The subset requires explicit object/array/string/integer/number/boolean types.
Supported constraints: recursive properties/required, boolean additionalProperties,
items, enum, minimum/maximum and numeric exclusiveMinimum/exclusiveMaximum.
Only title/description are non-validating annotations. Unsupported keywords are
rejected even on absent optional properties. It is not full JSON Schema.
Integral floats qualify as integers without coercion. Booleans are not numbers.
Non-finite values, non-JSON inputs and nesting beyond the limit are rejected.

Listings retain path/entries and name/type/size fields and directory-first sorting.
They can now be partial when targets are inaccessible, without per-entry warnings.
Some directory failures now use `path_unavailable` instead of `tool_failed`.
These are intentional compatibility changes requiring review.

## Independent review and outstanding risks

Review the complete `docs/security/tools-phase3c.patch`, the focused
`docs/security/tools-phase3b-to-phase3c.patch`, source and all three suites. Review schema semantics and error-code changes before integration.
Confirm the candidate blob hash and rerun on target operating systems.

Unresolved: SSRF/DNS/redirect restrictions, filesystem TOCTOU races, arithmetic
and traversal resource budgets, audit persistence/correlation IDs, safe errors,
and cross-agent authorization. This change does not sandbox hostile Python
plugins. Windows reparse points and platform permission behavior remain untested.
No race exploitation, live SSRF requests or exhaustion attacks were performed.

## Preservation policy

Meaningful fixes, experiments, tests and documentation should be preserved on
reviewable GitHub branches with descriptive commits and a development changelog.
Do not merge `main`, force-update history, deploy or publish credentials without
separate authorization. Inspect accessible uncommitted work before changing it;
Working Copy is a separate checkout and was not accessed by this checkpoint.
Keep credentials, private paths, raw local logs and unrelated files out of Git.
Large datasets and model checkpoints require separate authorized backups with
integrity manifests; this checkpoint does not back up those assets. Apply the
same principles to other projects in their respective repositories.
