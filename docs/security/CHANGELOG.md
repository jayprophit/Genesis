# Native tool security development changelog

## Phase 3J: isolated F06 CI assurance correction

- Work only on security/phase3j-ci-assurance, from verified PR #2 head d9b498015913.
- Validate complete case inventories, unique IDs, derived totals, runtime/source
  attestation and network guards; preserve correct early-stop NOT RUN accounting.
- Run all existing 186 checks and 11 contract methods (56 named negative mutations)
  normally and under -O on iPad, with no source/checkpoint or original-test change.
- Confirm controlled counterfeit: original classifier accepts PASS, corrected
  classifier rejects FAIL in both modes. This is not proof against compromised CI.
- Add separate draft-PR verification; retry only the two authorized capacity-
  cancelled macOS checks without changing PR #2's source branch or workflow.
- Preserve F01-F05, hardlink/workspace isolation, Phase 4 and mobile work separately.

## Phase 3H: source review, risk register and draft-PR preparation

- Verify live main/development ancestry and complete 25-file pre-review diff: no
  deletions or unrelated existing-file changes; preserve source/checkpoint/tests.
- Re-fetch all 18 successful Phase 3G jobs and evidence notices; independently
  reproduce 186 normal and optimized checks on iPad without network or training.
- Record bounded pre-existing calculator/parser/hardlink/approval/error findings
  on main and head, and the CI classifier producer-total coverage gap; no fixes
  or new accepted regression tests are implemented without separate approval.
- Add explicit ten-area security register, human-review merge gates, sanitized
  review evidence, reproduction provenance and input/output hash manifest.
- Propose (do not implement) the minimal import-only Phase 4 separation on its
  own branch. Prepare a DRAFT PR only; no merge, ready-for-review or deployment.

## Phase 3G: completed hosted evidence, no merge or deployment

- Preserve final run 49134963326 on tested commit 24ad3af450cbbe4f46ec48aa6622fe35a69104bd:
  all 18 jobs PASS; 15 OS/Python security jobs each pass 186 normal and 186 -O
  checks; three CPU package jobs each pass 24 real existing tests without training.
- Record actual OS/architecture/Python/dependency versions and source identity;
  macOS 3.10/3.11 completed after queuing, and Windows symlink cases were not blocked.
- Preserve superseded attempt 2 as 7 PASS / 5 FAIL / 6 cancelled NOT RUN;
  retain attempt 1 unchanged and distinguish failed history from final success.
- Add sanitized durable result reports and a SHA-256/Git-blob manifest.
- Keep production tools, package tests, checkpoint pins, historical artifacts and
  main unchanged; independent review and explicit merge authorization remain.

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


### Phase 3J hosted follow-up

- Separate draft PR #3: original F06 code run 50047633753 passed all 18 jobs; source/checkpoint/original checks unchanged. Per-job sanitized evidence is retained.
- Add the validator module to both relevant CI path filters (routing only).
- Preserve PR #2's bounded retries honestly: 3.14 PASS; 3.10 capacity CANCELLED/NOT RUN, zero steps; no further retry. No integration or merge.
