# Phase 3G: cross-platform CI, no deployment or neural training

Baseline: `c8f78fd4421adc79a349224b40ac8390bea3a76c` on
`security/tools-phase3c`. Production main is not modified.
Tools blob remains `1cdfd30f19ebffa01be4ceab7cce08ef1b7d895b`;
SHA-256 `200e5850e88d2f75f3fba49c8b0b39da30a2209306f1ef4cb422bd5274750e18`.
All 186 security cases, reviewed checkpoint pins and historical reports are unchanged.

## Workflow and proposed execution matrix

Workflow: `.github/workflows/genesis-cross-platform.yml`.

- Security: Ubuntu 24.04, Windows Server 2025 and macOS 15, each with CPython
  3.10, 3.11, 3.12, 3.13 and 3.14 (15 jobs). Each runs all 186 checks normally
  and under `-O`, with UTF-8 enabled and source attestation retained.
- Package CPU: one Python 3.12 job on each OS (3 jobs), separately installing
  NumPy 2.2.6, pytest 8.4.2 and PyTorch 2.9.1. Linux/Windows use explicit
  `2.9.1+cpu` wheels from the official CPU index. macOS uses the PyPI wheel;
  default device is explicitly CPU. No CUDA runtime is accepted.
- Python 3.10 is a declared-minimum compatibility target, not a claim about its
  upstream security-maintenance status. Actual patch versions/architectures are
  reported, not inferred from labels. The selected public macOS label currently
  targets ARM64; it does not establish Intel Mac compatibility.

Current official release refs and action.yml metadata were inspected. Immutable
pins are checkout v7.0.1 (`3d3c42e5aac5ba805825da76410c181273ba90b1`),
setup-python v7.1.0 (`6d4fd22b20465ccc0f7354476588e8df7c9ca0e0`) and
upload-artifact v7.0.2 (`cf430e030ddbb5b0abf93d22962f4752f3646cd9`).
They use Node 24 on GitHub-hosted runners. This is pin/provenance review, not a
complete third-party code audit. Primary dependency wheel availability was checked
against PyPI and the official PyTorch CPU index for CPython 3.12/Linux x64,
Windows x64 and macOS ARM64. Compatibility is established only by actual jobs;
transitive dependencies are not a fully hash-locked environment.

## Real package tests, deliberately not the full training suite

The CPU helper selects the existing 24 tests from test_model.py,
test_tokenizer.py, test_tools.py, test_agent.py and test_data.py. They exercise
actual PyTorch forward/loss/vision/KV-cache/generation, tokenizer, native tools,
scripted agent and data-shard code. One test verifies gradients with backward;
there are no optimizer updates. Small tokenizer BPE tests are not neural training.
Training/resume tests, private-corpus held-out tests and model-training drivers
are not selected. No checkpoints or datasets are downloaded. The helper rejects
unexpected collection counts, records skips as BLOCKED, and installs temporary
in-process guards against the training entry point and optimizer.step. These are
prohibitions, not fake model implementations.

## Classification and security

Test jobs have contents:read only, no provider credentials, no privileged
pull_request_target, no self-hosted runner, no deployment and no merge path.
Checkout does not persist credentials. Setup and approved package downloads use
network access; the standalone security tests retain their no-network guards.
Each security mode runs even if the other fails. A final evidence step fails the
job for FAIL, BLOCKED, wrong runtime/hash or missing reports; continue-on-error
is used only to collect evidence, not to grant success.

Actual OS, architecture, interpreter version, source hashes, totals and package
versions are recorded in JSON artifacts and job summaries. A small notice
annotation also exposes non-private evidence through the GitHub Checks API.
Artifacts retain evidence for 30 days; meaningful collected results must also
be preserved in a reviewed repository report. Raw private local logs and paths
must not be committed. GitHub-hosted logs contain only disposable CI paths.

Unsupported interpreter/dependency setup is BLOCKED/NOT RUN, not PASS. If a test
aborts without a report, its counts are unknown rather than invented. Windows
symlink privileges are not enabled or bypassed by this workflow. If unavailable,
those checks remain BLOCKED and the job fails. Junctions, OS permissions and
other filesystem behaviors remain separate from the suite's injected faults.

Push paths are scoped to workflow/source/tests/dependency configuration and the
CI helper. Later documentation/result-only commits do not automatically rerun the
matrix. Any preserved report must identify the exact tested workflow commit;
a later report commit must not be misrepresented as independently tested.

## Evidence status at workflow introduction

Actual hosted outcomes are NOT RUN until GitHub Actions produces them. The iPad
local baseline remains 186 PASS in each normal/optimized mode; that is not hosted
Linux, Windows or macOS evidence. Local helper syntax and classification checks
passed without installing dependencies or running package tests on iPad.

## Remaining scope

This does not establish Windows 10/11 desktop, macOS Intel, Linux distro-wide,
ARM Linux/Raspberry Pi, Android/iOS sandbox-wide, GPU/NPU or container support.
Raspberry Pi and Android need separate device/runtime jobs. SSRF/DNS/redirects,
TOCTOU, resource budgets, audit/correlation, cross-agent/Aetherius authorization,
HTTP auth/CORS, container isolation, Hermes and optional Nostr remain backlog.


## First hosted run and reviewed test-only portability correction

Workflow introduction commit: `ef9df197909ec58a47b6b00768d2abaade6fa001`.
Run: https://github.com/jayprophit/Genesis/actions/runs/49133813694 .
All 18 jobs completed: 5 PASS and 13 FAIL; none was silently skipped or labeled
success while checks were unavailable. All three real CPU package jobs passed
24/24 with zero prohibited-training attempts. Security passed initially only on
Linux Python 3.13 and 3.14. Full first-run counts are preserved in
`reports/security/ci-phase3g-attempt1.json`.

The failures exposed fixture/instrumentation assumptions, not a reason to relax
security requirements. Temporary roots are now canonicalized immediately after
creation, aligning the test paths with ToolContext's canonical workspace. This
addresses macOS temporary-path aliases and Windows temporary short-name aliases,
including absolute missing symlink targets. Broken internal links still MUST
return the original not_a_file refusal; no alternate error code was accepted.

On older Python versions, pathlib.resolve() itself calls Path.stat(). The scoped
fault/metadata guards now explicitly track ToolContext.resolve's phase. They
inject/count post-resolution handler stat calls, not incidental canonicalization
calls. Strict one-fault and zero-outside-handler-stat expectations are retained.
Resolver internals remain outside this narrow instrumentation claim, as already
documented before the correction. All 186 cases and all safety assertions remain;
there is no production-source or checkpoint-hash change. Both modes passed on
iPad after the test-only correction. Hosted rerun evidence is still required.


## Second hosted run: native path representation

Rerun commit: `6f6751422290c788479b6c9418672285077688c3`.
Run: https://github.com/jayprophit/Genesis/actions/runs/49134635392 .
All five Linux security versions passed after resolver-phase instrumentation.
Windows then passed the original 144 checks and reached the added search cases;
three comparisons incorrectly expected POSIX strings instead of native Windows
relative paths. Actual results contained the correct nested files with backslash
separators, not an escape or missing file. Expected paths now use str(Path(...));
negative subtree comparisons use path components, which also closes a potential
Windows false-positive in the test itself. Raw tool output and production behavior
are unchanged. All 186 cases and exact refusal codes remain. Both iPad modes
passed again; a further hosted run is required for final evidence.
