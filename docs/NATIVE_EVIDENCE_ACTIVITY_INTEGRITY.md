# Native Hive evidence and activity integrity

Base: 05c5cdf192b1cd725b9eff2293884e140bbdccbe.

Five new regression methods reproduced nine assertion failures on the exact
unchanged module. Actual baseline calls also showed a published fact mutated
through its caller's nested value, conflicting actor/action reused a request
identity, and a failed activity was rewritten as completed. Blackboard equality
coerced boolean/integer disagreement, repeated a record with identical
provenance, and accepted incomplete/nonfinite metadata. A checkpoint could be
resumed after later fact history was added.

Blackboard records now bind claimed key/source/agent/task/revision locally,
require finite typed JSON and bounded numeric confidence, detach inputs,
receipts and views, deduplicate exact revision replay and reject differing
payload or confidence at the same revision identity. Distinct typed values
are preserved as disagreements with claimed source/agent/task/revision and
truth_verified=false. Checkpoints include and verify a digest of current
fact history, refusing a stale local resume. The runtime's actual local cycle
continues to publish its claimed source and identity revision.

Activity records now bind request/actor/action, require the stated actor for
terminal transition, detach result snapshots and enforce immutable terminal
completed/failed outcomes. Identical retry is idempotent within this instance;
a fresh attempt needs a fresh request identity. Both stores are in-memory,
trusted-local fixtures, not authenticated claimants or evidence truth,
independently anchored custody, durable task recovery, external execution,
cross-store atomic checkpoint or exactly-once effects. Source fields are
declared rather than externally verified. No old stored state migration or
production qualification is claimed.

Existing partial GEN-REQ-0053-01 gains two exact contradiction/provenance
tests; all 123 IDs and statuses remain unchanged. Independent acceptance
remains false.
