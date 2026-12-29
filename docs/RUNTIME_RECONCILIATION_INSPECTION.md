# Local runtime completion receipts and read-only reconciliation inspection

Base: 7d37acd734971178620a09297e5524d392ed7011.

The unchanged runtime accepted a completed cycle record after replacing both
identity and Ghost with earlier valid local snapshots sharing the same
identity root. The resulting runtime reported cycles=0 while cycle-1 remained
completed and its recorded identity head did not exist in retained history.
Eight added regression methods on the exact base produce five assertion
failures and three errors, including the missing inspection entry point and
explicit receipt fields.

A completed runtime cycle (reserved cycle-N task IDs) must now refer to a
retained identity version with the matching cycle counter and goal. This
check executes before opening writable SQLite on reopen and before task
snapshot persistence. New runtime completions bind the exact SQLite memory ID,
content digest, graph ID and Ghost trace hash in the existing task result.
Legacy completed cycles with only goal and identity head remain readable if
the head is retained; their inferred evidence is never silently upgraded.

Operators may run:

    python -m genesis_model.runtime --root <existing-root> --inspect-recovery

This mode does not instantiate a runtime, create a writer claim, clear an
orphan marker, mutate snapshots, reclassify a running task, or replay work.
The report separates historical recorded status from retained evidence.
For an explicit runtime receipt in an apparently quiescent root it checks
the exact memory record/source/kind/content/evidence references, graph
record/content, and Ghost trace/identity/cycle-specific extra digest.
A missing graph or memory record, mismatched trace or identity head, malformed
receipt, or historical legacy receipt is surfaced for reconciliation, not
rewritten as a different terminal state. Running/interrupted tasks also need
reconciliation. Generic non-cycle task outcomes are reported without
pretending to verify their effects.

SQLite is opened immutable read-only only in a local observation without a
writer marker or any observed WAL/SHM/rollback-journal sidecars. If any sidecar
or marker is present, the report explicitly withholds current cross-file
evidence checks. Individual snapshot files are validated before reading, and
changed file fingerprints during inspection downgrade evidence to not checked.
This is a cooperative, best-effort read-only observation, not an atomic
cross-file snapshot or hostile-filesystem isolation. No automatic reconciliation,
external truth or exactly-once effects are claimed. The receipt is local
unkeyed evidence, not cryptographic authorization or independently anchored
custody. Same-user tampering with all matching state could evade local checks.
Earlier explicit memory deletion can legitimately make a historic receipt
incomplete; the operator report preserves the recorded outcome rather than
blocking deletion or inferring replacement evidence. No power/host-loss,
external provider, deployment or independent acceptance.

All 123 original requirements and statuses are preserved. Eight exact local
tests strengthen existing partial GEN-REQ-0062-08 without acceptance promotion.
