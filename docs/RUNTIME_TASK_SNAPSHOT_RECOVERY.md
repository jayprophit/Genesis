# Identity-bound local task snapshot recovery

Base: 0ddfc287bb3c309b4e85d77409fbc845caec85b9.

Nine new regression methods run with exact unchanged runtime/Hive source
produced seven assertion failures and two errors. Completed and claimed tasks
disappeared on reopen, even though identity/graph/SQLite memory persisted.
There was no durable task record to guard from corruption or foreign-root
replacement, and no terminal storage failure boundary.

The runtime now supplies its existing authoritative TaskBoard with a persistence
callback. Each accepted add/claim/terminal transition atomically replaces a
single bounded local JSON snapshot before making the next board state live.
The record binds the stable identity root (identity ID, owner and initial
version hash), typed task fields and an unkeyed SHA-256 digest. Initial
identity is stored before the first durable task transition so an abrupt
process exit before normal close can still recover the task-to-identity link.
Existing roots without task snapshots remain readable; no historical task
records are manufactured from legacy cycle counters.

Reopen validates exact record shape, typed bounded values, identity and
checksum, dependency presence and acyclicity, assignment and terminal outcome
consistency. Pending and completed/failed records are preserved. Previously
running claims become durable interrupted outcomes with reconcile_required=true.
They are not pending, cannot be silently reclaimed or completed, and do not
release dependent tasks. A verified child-process exit fixture exercises this
path after explicit removal of its orphan writer marker. The CLI snapshot
shows status counts, reconciliation task IDs and the last task snapshot digest.

A failed snapshot write leaves the live board unchanged. An externally changed
task file, including one with a recomputed different digest during this
writer's lifetime, prevents subsequent task transitions and other runtime
snapshot saves. If a runtime cycle cannot record a terminal result, it reports
reconciliation required rather than falsely completing; the running claim
is retained and classified interrupted on reopen.

Scope and limits: local cooperative single-writer, atomic replacement of one
file, not an append-only transition log, cross-file transaction, durable
external worker lease, exactly-once execution, hostile-filesystem defense,
external authentication, external pin or power/host-loss qualification. An
unkeyed structurally valid rewritten snapshot could be accepted after reopen;
legacy missing-file migration cannot distinguish deletion. Local task state
does not prove that an external effect happened. The runtime's existing
identity and memory mutations can still partially apply on failed cycles.
Interrupted or unresolved same-ID work requires explicit reconciliation, not
blind replay. The test fixture manually clears an orphan marker only after
its child has verifiably exited, and this must not be automated for unknown
writers. No external worker, deployment, provider or physical action qualified.

All 123 requirement IDs/statuses remain unchanged. Nine exact citations
supplement existing partial GEN-REQ-0062-08 and the native task source is
included in its evidence hashes. Independent acceptance remains false.
