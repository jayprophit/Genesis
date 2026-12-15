# Phase 3H — final security review and draft-PR assessment

## Status and review boundaries

**Assessment C: additional verification / explicit human risk acceptance required.**
The incremental validation and static-confinement improvements are supported;
this is not merge approval, unattended-execution approval or deployment approval.
No production-source corrections, test weakening, checkpoint changes, training,
merge, release, deployment or Phase 4 implementation were made in this phase.
Only review documentation and sanitized evidence are added.

This is a fresh source-focused review and authenticated GitHub evidence check by
the coding assistant, not a claim that a separate human or external security team
has approved the earlier assistant-authored work. Independent human review remains
required. A passing suite is evidence of its stated checks, not absence of flaws.

## 1. Live repository verification

Repository: `jayprophit/Genesis`; development branch: `security/tools-phase3c`.
At review start the live references were:

- main: `f8484cb9afcedded805eca3d7d12c03352b1a21c`
- development: `dcd26a628c4685a79e61576de8cfa25e3a59d806`
- exact Phase 3G tested code: `24ad3af450cbbe4f46ec48aa6622fe35a69104bd`
- development tree: `f481a55e7941c10cdd0f0ea3ec9c24f1eb6a3837`
- tools blob: `1cdfd30f19ebffa01be4ceab7cce08ef1b7d895b`
- tools SHA-256: `200e5850e88d2f75f3fba49c8b0b39da30a2209306f1ef4cb422bd5274750e18`

Authenticated comparison: six commits ahead, zero behind, merge base equals main.
History is main → `06af56a1a879` → `c8f78fd4421a` → `ef9df197909e` →
`6f6751422290` → `24ad3af450cb` → `dcd26a628c46`. No newer development commit,
open PR to main, or equivalent historical PR from this head existed at the initial
check. References are checked again before publishing the review and draft PR;
any unexpected movement requires stopping rather than overwriting it.

Complete tree comparison: main has 67 tracked files, reviewed development has 91.
There are **24 additions, one modification (`genesis_model/tools.py`), zero
removals**, no unrelated changed existing file, and no changed package/agent/model/
server/bridge implementation. Added files are confined to security tests,
workflow/helper, LF attributes and security documentation/reports/patches.
The later Phase 3H documentation-only additions are identified separately.

All 25 changed-file byte streams were checked against authenticated Git tree blob
IDs. The Phase 3G SHA-256 manifest and current checkpoint were independently
recomputed. Workflow, tests, source and checkpoint are identical between the
Phase 3G tested commit and the reviewed report commit; their five intervening
file changes are reports/documentation only. Historical reports and patches
remain intact; rollback can use preserved parents without rewriting history.
Public top-level function signatures in tools.py are unchanged.

Heuristic credential/private-path/email scanning plus manual diff review found no
such material in the 25 changed contents. This is not proof against every secret
format or a complete scan of pre-existing repository history. Existing author
metadata/history is not rewritten. Raw API caches, device paths, default-profile
metadata, local logs and unrelated project data are excluded from this backup.

## 2. Code review A–J

### A. Closed schema subset

`tools.py:171-306` preflights the whole schema, including absent optional fields,
before inspecting arguments. Supported explicit types, finite numbers, boolean/
number separation, recursive objects/arrays, JSON-aware enums, numeric bounds,
additionalProperties booleans and depth 32 are implemented consistently with the
documented closed subset. Unsupported keywords/types/shapes fail closed with
`unsupported_schema`. Invalid data produces `invalid_arguments`. Integral floats
are accepted as integer values without coercion. Empty enums are refused; null
has no explicit schema type. Schema-valued additionalProperties, unions,
references, regex/format and collection/string length constraints are deliberately
unsupported, not silently ignored. This is narrower than full JSON Schema.
Schema width, total collection size and magnitude/work budgets remain unbounded.

### B–C. Validation, approval and risks

`ToolRegistry.call:129-155` resolves/enables the tool, validates schema and data,
then asks approval, then executes the handler. Missing/refusing approval denies
both independent policy arms (`requires_approval` OR exact high risk). Native
write_file and http_get retain high risk and required approval; network also
requires context enablement and remains off by default. Low/medium without the
flag preserve prior automatic policy. The model never supplies authorization.
There is no per-agent ACL, frozen request, durable approval binding or isolation
of trusted callbacks; see F04 and R05. Unknown/custom risk labels are not checked
at registration, so trusted plugin registration must enforce its own policy.

### D–E. Filesystem boundaries

`ToolContext.resolve:75-81` canonicalizes then checks relative containment.
`list_dir:349-382` and `search_files:405-454` resolve entries before explicit
handler target metadata/result exposure. Outside, broken, looped, inaccessible
and non-regular entries are omitted. A single stat result determines listing
classification. Search explicitly schedules checked ordinary directories, avoids
automatic directory-alias descent, and permits an explicitly selected internal
alias root. Both preserve valid confined file links. Read/write retain the
canonical lexical-path check and existing size/approval rules.

These are static path safeguards, **not inode isolation or race-safe opens**.
Hardlink provenance is not checked (F03). Resolution and later stat/open/mkdir/
iterdir are separate operations (R02). Resolver internals can touch metadata;
read_file checks size before an unbounded read_text and does not protect against
growth after stat. List/search output caps do not bound total traversal work.
Real OS permission boundaries and Windows junction/reparse/mount semantics are
not established by injected faults or a green symlink suite.

### F–G. Parsing, errors and information

Native tokens and fenced fallback remain proposal formats. Malformed ordinary
JSON is ignored, not executed. Parser errors are not a distinct agent stop
condition; no parsed call is treated as an answer by agent.py:158-161. Duplicate
JSON keys, fallback ambiguity, response-size limits and non-JSONDecodeError
failures deserve bounded tests. F01/F02 demonstrate availability defects without
exhaustion. `ToolRegistry.call` returns structured errors, but its generic
exception string can disclose a full path (F05); list/search root errors are
more carefully sanitized. Protocol wrappers, result keys and default tools are
preserved, but arbitrary trusted handler outputs are not JSON-certified.

### H. Public behavior and compatibility

No public function signature, tool name, default approval/network policy,
ToolResult keys or control tokens changed. Intended differences requiring owner
review: unsupported schemas now fail instead of ignoring constraints; nested
invalid arguments/booleans/non-finite values are refused; integral floats satisfy
integer schemas; unsafe/inaccessible entries are omitted; missing/non-directory
search roots now fail rather than returning empty success; caught root errors
use `path_unavailable`. Partial listings/searches do not report each omission.
Basename fnmatch and OS-specific case behavior/native path separators remain;
ordering is not a stable search contract. No full JSON Schema compatibility claim.

### I–J. Regression quality and portability

The four standard-library suites have 39/81/24/42 cases (186 total), including 16
preservation checks and 51 focused rejection probes. They use real disposable
links/loops and real caps; permissions/disappearance faults are explicitly
injected. Safety assertions use always-active require, not Python assert, and
wrong-source/require(False) sentinel cases execute under -O. No production source
is edited by tests. Counts, error codes, handler/approval side effects and source
immutability are checked, but breadth/hostile plugin/resource/race/auth coverage
is not inferred from the count. Package pytest is intentionally separate.

Reviewed actual Phase 3G corrections against byte-attested Phase 3F test inputs:

1. ROOT.resolve() aligns fixture aliases with ToolContext's canonical workspace;
   it does not broaden permitted targets or alter production resolution.
2. Native Path strings/components replace POSIX-only expectations; negative
   subtree checks are stronger on Windows. Exact refusal codes are retained.
3. track_resolution excludes the whole ToolContext.resolve phase from scoped
   stat-fault/metadata counters. Post-resolution fault calls still must occur;
   listing still requires exactly one injected target fault. This properly
   measures the documented explicit-handler-stat contract, **not** all resolver
   operations. It could conceal a future bug moved into resolve; review that
   function independently and add a guard-sentinel/mutation test before expanding
   the claim. Current resolve contains canonicalization and containment, not an
   extra unguarded explicit handler stat. No current safety expectation was
   weakened into accepting an alternate result. F06 is a separate classifier gap.

## 3. Confirmed findings versus untested/source-level concerns

All F01–F05 below were reproduced on both main and the hardened source using owned
in-memory/temporary fixtures on CPython 3.14.7/iPadOS, with zero network attempts.
They are **pre-existing**, not regressions introduced by the reviewed hardening.
The main and hardened source bytes were unchanged after probes. These probes are
not new accepted regression tests and do not change the pinned 186-check suite.

| ID | Confirmed observation / evidence | Severity and disposition |
| --- | --- | --- |
| F01 | `calculator` accepts `(-1)**0.5` as ok with complex output; `render_tool_result` raises TypeError. `tools.py:323-346,594-595`; agent `_result_payload` likewise uses JSON serialization (not executed here). | Medium availability for an untrusted backend; no code execution demonstrated. Proposed: constrain arithmetic intermediates/results to supported finite JSON numbers and return structured refusal; add bounded test expecting no unserializable success. Non-blocking to the scoped static/schema improvement; blocks treating agent outputs as robust for unattended untrusted input. |
| F02 | A valid tool JSON block containing a 4,301-digit integer raises uncaught ValueError on this interpreter's integer-string limit. `_parse_call_json:582-585` catches only JSONDecodeError. | Medium availability; no exhaustion executed. Proposed parser byte/depth/proposal budgets and bounded handling of documented decoder failures. Regression: oversize numeric literal must yield a structured format refusal/no execution. A separate 1,100-level JSON probe did **not** raise here; RecursionError on other decoders is a source-level concern, not demonstrated cross-platform evidence. |
| F03 | An inside-workspace hardlink to an owned sibling fixture is read successfully, exposing that sibling's contents through a confined name. `resolve/read_file`. | High if another actor can populate workspace links and sibling secrets share a filesystem; no real secret accessed. Not a symlink-race demonstration. Proposed trusted dedicated workspace/inode policy plus platform-specific handle-based operations; ownership/link-count checks alone are not a complete solution. Blocks hostile/shared-workspace isolation claims, not this narrower incremental merge once accepted. |
| F04 | A trusted approval callback changes a previously valid integer to a string; the handler receives invalid data because it is not revalidated or snapshotted. `call:129-142`. | Medium integrity with a buggy/mutable in-process policy integration, not an unauthenticated remote approval bypass. Proposed immutable/canonical proposal plus post-approval validation and binding to context/tool/schema identity. Regression: callback mutation must not silently execute changed invalid input. |
| F05 | Approved write to an existing owned directory returns tool_failed containing the full absolute workspace path. `call:150-155`, `write_file`. | Low in a local trusted session, medium across tenant/network boundaries. Proposed public error codes/generic messages and private redacted correlated diagnostics; test with an injected sentinel path. No raw path is included in these review artifacts. |
| F06 | The CI classifier accepts fabricated 186-PASS producer totals with **empty per-case records** in both modes when the minimal runtime/hash fields and step outcomes agree. `ci_tools_evidence.py:66-92`. | Medium CI assurance/coverage gap. This is not evidence that any historical hosted job fabricated or omitted tests. The current runner derives totals from records and is source-reviewed; classifier trusts that producer. Proposed bounded classifier regression for missing/duplicate case identities, wrong report mode, source SHA-256 and network guard fields; independently verify unique suite/check inventories before claiming stronger tamper resistance. No helper change implemented. |

Credible source-level concerns, **not demonstrated exploitation**: SSRF/redirect
pivoting with approved network access; mutable-filesystem TOCTOU; arithmetic and
traversal CPU/memory exhaustion; broad CORS/unauthenticated HTTP; asserted bridge
authorization; trusted arbitrary plugin code. Each is recorded in the register.
Optional improvements: hash-locked transitive wheels/SBOM, immutable action-source
review beyond release provenance, explicit PR base filters, better report-failure
classification on malformed JSON, guard-sentinel tests, more case-sensitive/
case-insensitive filesystems and actual permissions/junction tests. These are
proposals, not silently implemented features.

## 4. Independent CI inspection and actual evidence

Workflow syntax is supported by actual successful GitHub execution, not merely a
local YAML parse. Push is restricted to this development branch and relevant code/
workflow/dependency paths. pull_request uses the same path filter, with no target
branch restriction (all repo PR bases can run it). Default PR lifecycle events
include opening a draft; absence of pull_request_target, provider credentials,
self-hosted runners, deployment/release steps and write permissions reduces risk.
Only contents:read is granted; checkout does not persist credentials. Concurrent
runs queue rather than cancelling in-progress work. No expression interpolates
untrusted PR titles/bodies into a shell command. Branch protection/required-check
administration was not changed or certified by this review.

Official release refs were rechecked and match full immutable action SHAs:
checkout v7.0.1 `3d3c42e5aac5ba805825da76410c181273ba90b1`;
setup-python v7.1.0 `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0`;
upload-artifact v7.0.2 `cf430e030ddbb5b0abf93d22962f4752f3646cd9`.
This is provenance/pinning review, not a complete action dependency audit.

Security matrix is 3 hosted OS labels × Python 3.10–3.14, both normal and -O,
fail-fast false, 15-minute job timeout, UTF-8/LF attestation. Python minors float
to setup-python patch versions; actual versions are recorded below. Independent
mode steps retain their original outcomes; continue-on-error only collects evidence.
The final classifier must pass or the job fails. Setup failures remain BLOCKED/
NOT RUN where reporting works; a missing/malformed report or absent interpreter
can prevent classification/artifact creation, but cannot make a job pass. Counts
without a produced report remain unknown, not invented successes. See F06 for the
additional per-case integrity check the classifier lacks.

Three separate Python 3.12 CPU jobs install actual NumPy 2.2.6, pytest 8.4.2 and
PyTorch 2.9.1 (explicit +cpu index on Linux/Windows). Binary wheels only; transitive
versions and wheel hashes are not fully locked. CUDA runtime must be absent and
the default device CPU. Helper selects the unchanged five existing package-test
files, checks static and collected counts 24, treats skips as BLOCKED, tracks
failures, and guards existing training entry points/optimizer steps. A backward/
gradient check is not an optimizer update. No training drivers, private-corpus
checks, resume suite, downloaded model or fake torch implementation is used.
These are trusted-test guards, not a process sandbox against malicious test code.

Authenticated run and **all 18 job records plus all 18 Checks evidence notices**
were re-fetched. Each notice matches the exact tested commit, source identity and
expected counts/runtime. The repository's durable report agrees with them.
Run: https://github.com/jayprophit/Genesis/actions/runs/49134963326

| Python target | Ubuntu 24.04 x86_64 actual | Windows Server 2025 AMD64 actual | macOS 15 ARM64 actual |
| --- | --- | --- | --- |
| 3.10 | 3.10.22 PASS | 3.10.11 PASS | 3.10.11 PASS |
| 3.11 | 3.11.18 PASS | 3.11.9 PASS | 3.11.9 PASS |
| 3.12 | 3.12.16 PASS | 3.12.10 PASS | 3.12.10 PASS |
| 3.13 | 3.13.18 PASS | 3.13.17 PASS | 3.13.17 PASS |
| 3.14 | 3.14.10 PASS | 3.14.10 PASS | 3.14.10 PASS |
| Selected CPU package / 3.12 | 24/24 PASS | 24/24 PASS | 24/24 PASS |

Every security cell means 186/186 normal **and** 186/186 -O, zero FAIL/BLOCKED/
NOT RUN. Total: 5,580 executions of 186 distinct checks, plus 72 selected package
test executions. Package notices record zero prohibited-training attempts.
Windows symlink cases were not skipped/blocked on these hosted machines.

All 18 artifact metadata records are present and unexpired at review time; their
names, digests and expiry dates are preserved in the JSON review evidence.
Archive payloads were not downloaded/revalidated during 3H: the authenticated
job/notice records and durable repository summaries were cross-checked instead.
Artifacts are disposable with 30-day retention; sanitized durable reports remain.
No iPad paths or raw local logs are published. Test network guards are in-process
urllib/socket guards, not network isolation at the OS level. Dependency downloads
are separate and permitted. No live tool HTTP/SSRF requests were made.

Additional local review rerun: all 186 cases PASS normally and under -O on
CPython 3.14.7/iPadOS, all 16 preservation checks PASS, network attempts zero.
This is extra iPad evidence, not another hosted job. Real PyTorch package tests
were **not rerun locally** (dependency unavailable). The hosted 24-test results
remain the evidence for them. No new Phase 4 agent run occurred.

No untested Intel macOS, Windows desktop/ordinary-user symlink privileges, ARM
Linux/Raspberry Pi, Android, mobile-wide sandbox, GPU/NPU, container, bridge,
Hermes or Nostr compatibility is claimed. Python 3.10 compatibility is not a
security-maintenance endorsement. PR merge-ref CI is a separate event from the
historical push run and must be reported from actual records, not pre-declared.

## 5. Security register

Severity is conditional on the stated threat model. "Incremental" means this
bounded schema/static-entry-confinement PR, not permission to expose the system.
No item below was corrected by Phase 3H.

### R01 — SSRF, DNS and redirects
- Component/evidence: `http_get`, tools.py:461-472; only scheme prefix, approval,
  allow_network flag, timeout and response read cap; urllib follows redirects.
- Severity/threat: **High** if a hostile model/URL can persuade approval while the
  process reaches internal services, metadata endpoints or DNS-rebound addresses.
- Demonstrated: **No** network exploitation or real tool HTTP request.
- Mitigations: network off by default, independent high-risk approval, 10s timeout,
  body cap. These are not destination restrictions or a whole-request deadline.
- Proposed: explicit endpoint policy, resolve/check every address and redirect,
  prevent re-resolution pivots, deny credentials/private destinations by policy,
  egress proxy/OS policy and bounded redirection/read budgets.
- Gates: incremental **non-blocking only with accepted network-off scope**;
  unattended approved-network use **BLOCKED**; remote tool deployment **BLOCKED**.

### R02 — TOCTOU, symlink races, hardlinks
- Component/evidence: resolve/list/search/read/write separate checks and operations;
  F03 reads a sibling through a real owned hardlink. No descriptor-based boundary.
- Severity/threat: **High** when an adversary/co-tenant can mutate workspace entries,
  parent directories, mounts or shared inodes between check and use.
- Demonstrated: contained **hardlink alias read yes** on main and head; race,
  reparse/mount or victim-secret exploitation **not run**.
- Mitigations: canonical containment, outside-link omission, no automatic directory
  alias descent, write approval. Trusted dedicated workspace is operationally needed.
- Proposed: platform-specific rooted handle/open policy, constrained ancestry,
  atomic approved writes and dedicated ownership/filesystems; establish an explicit
  hardlink/mount policy and tests. No portable Path.resolve-only sandbox promise.
- Gates: incremental **non-blocking with static/trusted-workspace limitation**;
  unattended shared/untrusted workspace **BLOCKED**; remote filesystem service **BLOCKED**.

### R03 — Arithmetic, memory, parser, I/O and traversal budgets
- Component/evidence: `_safe_eval`, parser, list_dir/search_files/read_file and agent
  step loop. Expression length 200 and exponent magnitude 12 do not bound growing
  intermediate integers; output caps do not bound enumeration. Read uses stat then
  read_text. Multiple tool proposals can execute inside one agent step. F01/F02.
- Severity/threat: **High** availability impact for adversarial tasks/workspaces.
- Demonstrated: bounded serialization failure and parser ValueError **yes**;
  CPU/memory exhaustion and filesystem-growth attacks **not run**. A 1,100-level
  JSON parse did not fail on this interpreter; other decoder recursion is untested.
- Mitigations: depth 32 for schema/arguments, expression/output/nominal byte caps,
  HTTP timeout, agent step bound and hosted CI timeouts. None is a full work budget.
- Proposed: AST/intermediate bit-length and operation limits; JSON bytes/depth/call
  count; cumulative traversal entries/time/memory; streaming bounded reads/writes;
  fail-closed cancellation and structured errors. Add bounded sentinel tests first.
- Gates: incremental **non-blocking with no exhaustion-resistance claim**;
  unattended adversarial-input execution **BLOCKED**; remote deployment **BLOCKED**.

### R04 — Durable auditing and correlation
- Component/evidence: ToolResult.duration_ms, AgentEvent and AgentResult are returned
  in memory; ToolCall.call_id is not populated/bound by parsing or used in results;
  no durable sink or approval/execution correlation. Agent timestamps are not IDs.
- Severity/threat: **Medium**, high assurance impact in unattended/multi-actor use
  where a denial, approval or external action must be attributable and reconstructible.
- Demonstrated: source-level absence; log-tampering exploitation **not run**.
- Mitigations: structured results/events and returned local traces; CI has immutable
  commit/run/job identifiers. CI evidence is not a runtime audit system.
- Proposed: host-generated execution/request/approval IDs, durable redacted sink,
  integrity/retention/access policy, explicit failure behavior on audit loss.
- Gates: incremental **non-blocking**; unattended accountability-required use
  **BLOCKED**; remote multi-user deployment **BLOCKED**.

### R05 — Identity, permissions and approval binding
- Component/evidence: ToolContext lacks a principal/ACL; tool risk/flag policy,
  mutable ToolSpec and callback objects, F04. Low/medium tools auto-run by design.
- Severity/threat: **High** across agents/tenants; **Medium** for accidental trusted
  callback mutation. A model proposal must never be its own approval or identity.
- Demonstrated: callback mutation to invalid arguments **yes**; outsider forging
  an actual owner decision **not demonstrated**.
- Mitigations: validation before callback, independent high/flag gates, default
  deny high-risk, network context flag. Approvers/handlers are explicitly trusted.
- Proposed: immutable canonical request, revalidation after approval, strict policy
  decisions, authenticated host identity, per-tool scopes, single-use approval
  binding to argument digest/tool/schema/context/expiry and execution ID.
- Gates: incremental **non-blocking within trusted single-host callback contract**;
  unattended delegated/multi-agent use **BLOCKED**; remote multi-tenant use **BLOCKED**.

### R06 — Aetherius / Agent Bridge assumptions
- Component/evidence: aetherius_bridge.py:78-83 supplies trusted_agent_id and
  owner_authorized=True itself; :98-115 registers low-risk unrestricted-object
  adapters. Import also depends on a pre-existing machine-specific external path.
  External router implementation is not in this repository/review.
- Severity/threat: **High** if adapter naming is mistaken for verified authority or
  phase4 external tools gain non-harmless effects. Local code asserts identity.
- Demonstrated: source evidence only; actual external dispatch/exploitation **not run**.
- Mitigations: prefix-limited phase4 executor, consumer-owned registry/router,
  stated harmless-tool scope; external guarantees are not independently verified.
- Proposed: no unconditional authorization assertion; authenticated host context,
  real scopes/approvals/schema mapping/correlation and adapter contract tests on
  a separate branch. Remove machine-specific discovery through configuration.
- Gates: incremental **non-blocking because bridge is unchanged/out of scope**;
  unattended bridge use **BLOCKED**; remote bridge deployment **BLOCKED**.

### R07 — HTTP authentication, exposure and CORS
- Component/evidence: server.py:112-172 has wildcard CORS, no caller authentication,
  broad error text, caller-controlled max_steps; :178-200 defaults localhost but
  accepts other hosts. There is no authorization boundary per workspace/tool.
- Severity/threat: **High** if remotely exposed or a hostile browser/local process
  reaches loopback; default localhost alone is not authentication.
- Demonstrated: source-level review only; server was **not started**, no requests.
- Mitigations: loopback default, native write/network approval defaults, 5MB nominal
  request limit and runtime lock. Default runtime passes no write approver.
- Proposed: authenticated caller + ACL/Origin/CORS policy, safe errors, bounded
  positive Content-Length/body/time/step limits, rate limits and TLS/egress policy
  before network exposure. Do not infer permission from a local address.
- Gates: incremental **non-blocking (unchanged server)**; unattended web-accessible
  runtime **BLOCKED**; remote deployment **BLOCKED**.

### R08 — Container and process isolation
- Component/evidence: registry handlers/callbacks/model/test code execute in-process
  with application authority; no OS sandbox/container is provided by tools.py.
- Severity/threat: **High** for hostile Python plugins, external code or multi-tenant
  workloads; pure Python validation cannot contain a malicious in-process handler.
- Demonstrated: architectural/source evidence only; escape tests **not run**.
- Mitigations: trusted builtin handlers, static path policy, no shell builtin,
  read-only ephemeral GitHub job permissions. These do not isolate application code.
- Proposed: separate least-privilege worker/process/container boundary, mounts and
  credentials scoped per execution, egress restrictions and enforceable budgets;
  retain existing registry as a policy layer rather than replace it.
- Gates: incremental **non-blocking**; unattended untrusted-code execution **BLOCKED**;
  remote hostile/multi-tenant execution **BLOCKED**.

### R09 — Cross-platform filesystem security
- Component/evidence: real CI x64 Linux/Windows Server and ARM64 macOS; real static
  symlinks pass, while permissions are injected. Path.resolve, fnmatch case policy,
  device/reparse/mount/UNC/ADS/hardlink semantics differ by filesystem/OS.
- Severity/threat: **High** for an isolation claim on an unverified target; otherwise
  compatibility risk scoped to how the application is deployed.
- Demonstrated: only the recorded jobs and local iPad fixtures; no actual ACL,
  Windows desktop privilege, junction/reparse, Intel macOS or ARM Linux certification.
- Mitigations: native paths, canonicalized fixtures, LF pins, OS/Python matrix,
  honest BLOCKED outcomes and explicit no-sandbox documentation.
- Proposed: separate real-device/ACL/reparse/hardlink/mount tests with expected
  refusal semantics; examine device/alternate-stream targets before writes.
- Gates: incremental **non-blocking for recorded static policy/configurations**;
  unattended hostile-filesystem isolation **BLOCKED**; new-target deployment **BLOCKED**
  until target-specific verification and other deployment gates pass.

### R10 — Plugins, external models and remote proposals / supply chain
- Component/evidence: ToolSpec accepts trusted arbitrary handlers; schemas/risks
  are mutable; parser accepts proposals but has no authenticated principal.
  Remote model text is untrusted, while CI actions are pinned and transitive
  dependency wheels are not fully hash-locked. F06 records producer trust in CI.
- Severity/threat: **High** when external code is loaded, remote text is promoted
  to authority, or a compromised dependency executes in the application process.
- Demonstrated: no malicious plugin/model/dependency compromise. F06 is a bounded
  fabricated-report acceptance probe, not a historical hosted test omission.
- Mitigations: arguments checked, no eval/shell builtin, high-risk approvals,
  pinned action commits, CPU dependency primary pins, read-only PR runner token.
- Proposed: reviewed plugin allowlists/provenance and immutable policy metadata;
  never accept identity/approval from model/tool text; isolate external code;
  lock/hash dependencies; validate independent case inventories in CI. Keep
  Hermes/Nostr and unrelated integrations off this branch.
- Gates: incremental **non-blocking with trusted-code/producer assumptions explicitly
  accepted**; unattended untrusted plugin/remote proposal execution **BLOCKED**;
  remote deployment **BLOCKED** pending R01–R09 as applicable.

## 6. Merge gates and exact next action

| Gate | Status | Meaning |
| --- | --- | --- |
| Source integrity verified | PASS | Authenticated blob + SHA-256 + checkpoint; source unchanged since tested revision. |
| No unrelated changes/deletions | PASS | Full main/head tree comparison, not path-limited diff. |
| Test integrity preserved | PASS | 186 retained; reviewed portability diff and normal/-O local rerun; F06 limits classifier independence. |
| Applicable historical GitHub CI successful | PASS | Actual 18 jobs and notices for exact 24ad3af tested code; report-only descendants are not independently claimed runs. |
| No defect found invalidating intended incremental improvement | PASS | No demonstrated regression in closed-schema/static-entry confinement; pre-existing defects/limits explicitly remain. This is not a no-vulnerability claim. |
| Compatibility changes documented | PASS | Closed subset, exact refusal/omission/native-path policies recorded. |
| No newly detected secrets/private data in proposed contents | PASS | Scoped scan/manual diff; full legacy-history audit NOT RUN. |
| Rollback via Git history | PASS | Parent chain intact; main not changed. |
| Outstanding risks accurately documented | PASS | F01–F06 and R01–R10; no invented exploitation or platform evidence. |
| Independent human review requirements identified | PASS | Reviewer must inspect validator, portability counters, action/helper trust and accept residual risks. |
| Independent human approval / residual-risk acceptance obtained | BLOCKED | Not supplied; assistant review cannot self-approve prior work. |
| PR-specific merge-ref CI | NOT RUN | At report creation no PR existed; inspect actual records after draft opening, do not inherit push status as a new PR result. |
| Phase 4 offline agent execution | NOT RUN | Explicitly deferred; current eager imports need an approved separate branch. |
| Unattended or remote deployment security | BLOCKED | No deployment approval; applicable register controls unresolved. |

**Conclusion C** is a process/verification hold, not a demand to silently expand
this hardening branch into a full sandbox rewrite. Owner/reviewer must accept the
bounded scope and triage F01–F06 (including whether the classifier regression is
a pre-merge requirement), review the draft's actual CI state, and explicitly
authorize any next change. If they require stronger malformed-input or independent
per-case attestation guarantees, approve those bounded tests/fixes separately,
keep every existing test, update pins only with review and rerun affected hosted
coverage before reconsidering merge. No production fix is implemented here.

Next action: review the DRAFT PR and this register, record human risk acceptance
or request named corrections. Do not merge, mark ready, deploy or start Phase 4
implicitly. The proposed isolated Phase 4 plan is `docs/security/PHASE4_PLAN.md`.

## Appendix: exact bounded review probe harness

The following is preserved experiment provenance, **not a new accepted CI test
or production implementation**. It was run from an isolated review folder with
byte-attested `main/` and `head/` snapshots (tools.py at both refs and the CI helper
in head). It creates/cleans owned fixtures, never starts the agent/server, guards
network, writes sanitized booleans/classifications and checks source immutability.
Its fabricated classifier inputs are deliberately not authentic hosted evidence.
Do not interpret a finding reproduction as a newly passing safety regression.
The proposed future regression should assert refusal/safe behavior instead.

```python
"""Bounded read-only Phase 3H review probes; not a production fix or Phase 4."""
from pathlib import Path
import importlib.util, sys, tempfile, json, os, socket, urllib.request, hashlib
from unittest.mock import patch

B=Path(__file__).resolve().parent
records=[]
network=[]
def deny(*a,**k):
    network.append(True)
    raise RuntimeError('Network prohibited in Phase 3H review probes')
def load(file,name):
    spec=importlib.util.spec_from_file_location(name,file)
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module);return module
before={label:(B/label/'genesis_model/tools.py').read_bytes() for label in ['main','head']}
with patch.object(urllib.request,'urlopen',deny),patch.object(socket.socket,'connect',deny),patch.object(socket.socket,'connect_ex',deny):
 for label in ['main','head']:
    m=load(B/label/'genesis_model/tools.py','phase3h_'+label)
    with tempfile.TemporaryDirectory(prefix='genesis-review-') as tmp:
        root=Path(tmp).resolve();ws=root/'workspace';ws.mkdir();ctx=m.ToolContext(ws);reg=m.default_registry()
        r=reg.call('calculator',{'expression':'(-1)**0.5'},ctx)
        error=None
        try:m.render_tool_result(r)
        except Exception as exc:error=type(exc).__name__
        records.append({'probe':'complex_calculator_result','revision':label,'registry_ok':r.ok,'value_type':type(r.output['value']).__name__ if r.ok else None,'render_error':error})
        n=min(sys.getrecursionlimit()+100,3000)
        raw='{"name":"calculator","arguments":{"expression":'+('['*n)+'0'+(']'*n)+'}}'
        error=None
        try:m.parse_tool_calls('<|tool_call|>'+raw+'<|/tool_call|>')
        except Exception as exc:error=type(exc).__name__
        records.append({'probe':'deep_json_parser','revision':label,'nesting':n,'uncaught_parser_exception':error})
        digits=sys.get_int_max_str_digits()
        if 0 < digits < 10000:
            raw='{"name":"calculator","arguments":{"expression":'+('1'*(digits+1))+'}}'
            error=None
            try:m.parse_tool_calls('<|tool_call|>'+raw+'<|/tool_call|>')
            except Exception as exc:error=type(exc).__name__
            records.append({'probe':'oversized_json_integer_parser','revision':label,'decimal_digits':digits+1,'uncaught_parser_exception':error})
        else:
            records.append({'probe':'oversized_json_integer_parser','revision':label,'classification':'NOT RUN','reason':'No suitably bounded interpreter integer-string limit'})
        seen=[]
        def approve(call,tool):call.arguments['value']='invalid-after-approval';return True
        def handle(args,context):seen.append(args['value']);return 'fixture'
        schema={'type':'object','properties':{'value':{'type':'integer'}},'required':['value'],'additionalProperties':False}
        registry=m.ToolRegistry([m.ToolSpec('probe','Owned in-memory review fixture',schema,handle,risk='high')])
        r=registry.call('probe',{'value':1},m.ToolContext(ws,approver=approve))
        records.append({'probe':'approval_mutates_validated_argument','revision':label,'registry_ok':r.ok,'handler_received_invalid_value':seen==['invalid-after-approval']})
        (ws/'directory').mkdir()
        r=reg.call('write_file',{'path':'directory','content':'fixture'},m.ToolContext(ws,approver=lambda c,t:True))
        records.append({'probe':'generic_error_disclosure','revision':label,'registry_ok':r.ok,'error_code':r.error_code,'contains_absolute_workspace':str(ws) in r.error})
        sibling=root/'owned-sibling.txt';sibling.write_text('Disposable Phase 3H marker.',encoding='utf-8')
        try:
            os.link(sibling,ws/'hardlink.txt')
            r=reg.call('read_file',{'path':'hardlink.txt'},ctx)
            record={'probe':'owned_sibling_hardlink','revision':label,'fixture_status':'EXECUTED','registry_ok':r.ok,'reads_sibling_content':r.ok and r.output['content']=='Disposable Phase 3H marker.'}
        except (OSError,NotImplementedError) as exc:
            record={'probe':'owned_sibling_hardlink','revision':label,'fixture_status':'BLOCKED','reason':type(exc).__name__}
        records.append(record)
 # Classifier trust/coverage probe: authentic source identity and runtime, fabricated
 # producer totals with no per-case list. This is NOT an assertion that hosted CI
 # produced such an artifact, only that the independent classifier does not check it.
 helper=load(B/'head/scripts/ci_tools_evidence.py','phase3h_ci_helper')
 with tempfile.TemporaryDirectory(prefix='genesis-ci-review-') as tmp:
    helper.ARTIFACTS=Path(tmp)
    for mode,opt in [('normal',0),('optimized',1)]:
        doc={'mode':'all','summary':{'PASS':186,'FAIL':0,'BLOCKED':0,'NOT RUN':0},'checks':[],
             'execution':{'optimization':opt,'python_version':'3.14.7'},
             'source_integrity':{'status':'PASS',**helper.identity()}}
        (Path(tmp)/('security-'+mode+'.json')).write_text(json.dumps(doc))
    from types import SimpleNamespace
    r=helper.security_report(SimpleNamespace(python='3.14',normal_outcome='success',optimized_outcome='success',setup_outcome='success'))
    records.append({'probe':'classifier_accepts_totals_without_case_records','revision':'head','fabricated_producer_report':True,'classification':r['classification'],'actual_hosted_evidence_invalidated':False})
for label,raw in before.items():
    if (B/label/'genesis_model/tools.py').read_bytes()!=raw:raise RuntimeError('Source changed')
if network:raise RuntimeError('Network attempted')
report={'scope':'Owned temporary fixtures/in-memory probes only; no production source changes, no agent execution, no training, no external tool-network requests.','runtime':{'python':sys.version.split()[0],'platform':sys.platform},'guarded_network_attempts':len(network),'source_unchanged':True,'records':records}
(B/'bounded-probes.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
```
