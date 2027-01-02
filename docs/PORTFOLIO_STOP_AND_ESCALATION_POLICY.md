# Portfolio stop-and-escalation policy

Addendum to the Universal Portfolio Engineering Directive (Jubilant Fishstick / all Pi chats).
Applies to every Pi chat and orchestrator, in the shared Codespace and in any repository.

## 1. Stop conditions (halt the current work item and escalate)

Stop when any of these holds — do not push through them:

1. **Owner decision required** — merge/close of PRs, deletion of branches, repositories or files owned by others, history rewrite, licence or security changes, any spending or creation of paid infrastructure.
2. **Permission or credential boundary** — an authorised attempt returns 403/401/404 (e.g. missing token scope). Make one verified attempt; record the exact error; try at most one authorised alternative (API vs Actions vs file route); then stop and escalate. Never request, print or invent credentials.
3. **Conflict with another agent's work** — overlapping branch/worktree, contradictory requirement or shared-file collision. Do not resolve by overwriting; stop and escalate for reconciliation.
4. **Repeated identical failure** — the same command or test fails 3 consecutive times with the same error and no new hypothesis: stop, keep the failure evidence, switch to a ready independent batch if one exists, and escalate.
5. **Safety or privacy** — destructive/irreversible operation (force-push, broad delete outside own worktree, deleting checkpoints or evidence), suspected secret, credential or private-data exposure: immediate stop, nothing published, escalate. Never paste a secret anywhere (including chat or logs).
6. **Shared-resource limits** — Jubilant Fishstick has 4 cores / 16 GB RAM / ~4 GiB free. Stop heavy work if free storage < 2 GiB, RAM use > 90 % for 5 minutes, or another agent's heavy build is running; announce and pick a lightweight task.
7. **Evidence integrity** — when publication or results cannot be verified (blob-hash mismatch, missing CI status, artifact digest unreadable): do not claim success; stop and report exactly what is unverified.
8. **Undefined acceptance** — acceptance criteria missing or contradicting the directive (including "is it 100 %?"): stop and ask for the definition rather than inventing a denominator.

## 2. Escalation ladder

1. **Self-remediate within authorisation** — one alternative route per blocker (e.g. GitHub Actions instead of Codespace shell, API instead of git push, bounded smaller experiment). Max 2 attempts per blocker.
2. **Record in Hive Mind shared work memory** — stable work ID, repository, requirement, scope, blocker, attempts, evidence, next action. Preserve failed attempts and retries; never overwrite history.
3. **Notify Projects Pi** (interim orchestrator) — repo, branch, HEAD, exact command, error text, what was attempted, the decision requested.
4. **Notify the owner (Jonathan)** — for merges, spending, credentials, deletions, security and policy changes.
5. **Independent review authority** — for acceptance only. No agent accepts its own work; CI passing is not acceptance.

## 3. Prohibited regardless of "progress"

- Bypassing permissions or fabricating credentials/identities.
- Relaxing tolerances, disabling checks or deleting failing tests to obtain a pass.
- Hand-transcribing Base64; only encoder output may be published, checked against the Git blob hash `sha1("blob <len>\0" + bytes)`.
- Claiming execution, publication, compatibility or acceptance that was not verified.
- Force-pushing shared branches, deleting other agents' worktrees, branches or evidence.
- Marking independent acceptance, owner approval or completion on the basis of CI alone.

## 4. What every stop must report (final message and work record)

- Work ID / requirement and repository; branch and HEAD.
- Exact command(s) and exact error text; number and variation of attempts.
- Evidence paths, artifact IDs, digests; resource cost (time, storage, RAM).
- Work status: `BLOCKED — ESCALATED` with the decision needed and from whom.
- The next executable step once unblocked (so another assistant can resume).

## 5. Resume rule

A blocked item stays `BLOCKED — ESCALATED` until the named decision, credential or passing test is provided. On resume, re-verify the remote head before writing — other agents share the same repositories.

## 6. Resource and expenditure guard

Additional expenditure stays £0 unless explicitly authorised by the owner. Existing free Codespace allowance may be consumed; heavy installs are deferred while free storage is under 2 GiB, and only one heavy job (build, training, dependency install) runs at a time.
