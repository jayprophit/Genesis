# Local native Hive task lifecycle integrity

Base: ccc46222c189157601ea568d75950653aa20e7dd.

Actual unchanged-module reproductions: completing an unclaimed task succeeded;
a second completion overwrote its terminal result; a returned record could
mutate stored result data; resuming an older checkpoint rewound a completed
task to pending; an unregistered implementer could receive an "independent"
review receipt. The runtime also recorded completion before ingestion and
snapshot save; deterministic injected failures left the task falsely completed.
Eleven added tests run against the exact baseline reported seven assertion
failures and seven errors, including old method signatures that cannot enforce
the new claimant-bound interface. The concurrent-claim case already passed
on the baseline and is retained as positive coverage, not a reproduced race.

The TaskBoard now validates new pending records, rejects unknown or incomplete
dependencies, requires an explicit claimant on terminal transitions, validates
bounded typed JSON results, detaches inputs/receipts/state views and prevents
terminal outcome replacement. Identical terminal retries by the same claimant
are idempotent; result replacement and status reversal fail. A per-board lock
serializes competing claims. Native Hive claims additionally require a
registered specialist and matching declared role/capability. Role and
specialist registrations and snapshots are detached. Dependency fixtures show
two eligible specialists handling ordered local task outputs.

Local checkpoint snapshots are detached; resume verifies that task state
matches rather than overwriting newer history or pretending to restore a
durable worker. Reviewer assignment requires distinct registered participants,
review role/capability and declared review permission. It explicitly reports
assigned_not_performed and independent_acceptance=false, not review completion.
Runtime marks the task completed only after local operations and save return,
and records failure if an operation raises. Review lease cleanup runs in
finally. A closed runtime cannot enter its optional local agent loop.

Scope: trusted local configuration and claimant identifiers, not authenticated
worker identity, external worker execution, durable task history, remote
orchestration, exactly-once effects or transactional rollback across the
runtime. Failed cycles can retain already-applied identity/memory effects;
the persisted cycle counter counts attempts and the in-memory task board is
not persisted. Checkpoints cover task snapshot equality, not blackboard,
leases or all runtime state. Worker review assignment is expressly not an
independent review. No real provider, remote action or physical action was
qualified.

Existing GEN-REQ-0051-11/-12 partial scoped citations are supplemented by exact
native fixture tests and source binding; all 123 IDs/statuses remain unchanged.
The hosted stdlib gate now executes the native Hive test module. Independent
acceptance remains false.
