# Native tool security development changelog

## Phase 3G: platform-native path comparisons

- Diagnose the second run's Windows search comparison failures after all 144
  original checks passed; correct POSIX-only expected strings using Path.
- Strengthen negative subtree checks using path components on every OS.
- Preserve native API output, all 186 checks and production source unchanged;
  obtain new hosted evidence rather than accepting the earlier failures.

## Phase 3G: first hosted failures and test-only portability correction

- Preserve the first 18-job hosted run: 5 PASS / 13 FAIL; all three real CPU
  package jobs passed 24 existing tests without neural training or optimizer updates.
- Canonicalize disposable temporary roots to align macOS and Windows aliases
  with the canonical workspace used by ToolContext.
- Separate resolver-internal stat calls from post-resolution fault/metadata
  instrumentation on older Python, preserving strict safety expectations.
- Preserve all 186 checks, refusal codes and production source; rerun the matrix
  rather than suppressing failures or labeling unavailable features as success.

## Phase 3G: hosted cross-platform verification infrastructure

- Add a read-only, immutable-action-pinned GitHub Actions workflow: 15 security
  jobs across Linux/Windows/macOS and Python 3.10-3.14, normal and optimized modes.
- Add three separate Python 3.12 CPU package jobs with reviewed primary dependency
  pins and 24 existing tests; neural training and optimizer updates are prohibited.
- Preserve actual platform/source/count evidence, including FAIL/BLOCKED/NOT RUN;
  unsupported symlink/dependency setup cannot silently become a passing job.
- Keep the 186 security checks, tools source and historical reports unchanged.
- Hosted outcomes are pending at workflow introduction; no deployment or merge.

## Phase 3F: confined search and always-active test integrity

- Replace implicit recursive glob descent with checked per-entry traversal.
- Omit outside, broken, looped, inaccessible and non-regular targets; preserve
  internal file links and explicit confined directory-alias roots.
- Preserve the 144 behavioral checks and add 42 bounded regressions, including
  real listing truncation and independent approval-policy arms.
- Centralize reviewed source hashes; separate attestation and behavior modes;
  keep critical safety guards effective under Python -O.
- Preserve sanitized failure details and accurate execution-platform metadata.
- Correct stale comments without changing the native protocol or tool permissions.
- Verify 186 PASS in normal and optimized CPython 3.14.7 on iPadOS; all 16
  preservation checks pass in each. Other platforms and actual OS permissions
  remain unverified. No merge, deployment or production-model changes.
- Retain every historical Phase 3C report, review document and patch unchanged.

## Phase 3C / Phase 3D preservation checkpoint

- Preserve the exact tested Phase 3C `genesis_model/tools.py` candidate.
- Harden the schema subset and directory-list confinement without changing the
  native tool-call protocol, registry interfaces or approval requirements.
- Correct broken-link classification; retain valid confined internal links.
- Preserve 39 regression, 81 focused and 24 listing checks as portable standalone
  standard-library tests, with a runner and sanitized per-check results.
- Verify repository-ready tests: 144 PASS, 0 FAIL, 0 BLOCKED, 0 NOT RUN;
  all 16 preservation checks pass.
- Include the complete original-to-candidate patch and independent-review notes.
- Leave SSRF, filesystem races, resource budgets, audit logging and cross-agent
  authorization for separately reviewed work.
- Development branch only: no merge, deployment, checkpoint changes or history rewrite.
