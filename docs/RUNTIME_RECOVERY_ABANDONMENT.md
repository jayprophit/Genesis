# Explicit local recovery disposition and attempt identity high-water

Base: 79eb4c70a65fd8980b35006be756484db377008f.

Actual unchanged baseline: cycle-1 was claimed, the identity attempted-cycle
counter reached 1, then the runtime reopened with cycle-1 interrupted. Calling
run_cycle completed cycle-2 while cycle-1 remained unresolved, bypassing the
reported reconciliation boundary. A task allocated or failed before advancing
the persisted counter also caused a duplicate cycle-ID dead end: no explicit
disposition or new attempt identity. Eight regression methods ran against the
exact original modules and produced two assertion failures and six errors,
including the absent recovery disposition API.

A new runtime cycle refuses any pending/running/interrupted reserved cycle ID
before identity, memory or other cycle mutation. The attempt number advances
from the highest of the identity counter and retained cycle IDs, preventing
reuse after a failed or explicitly abandoned attempt. It counts attempts,
not successful external outcomes.

After inspecting a root's local state, an operator who has decided not to
replay a pending or interrupted task can explicitly record that decision:

    python -m genesis_model.runtime --root <existing-root> --inspect-recovery
    python -m genesis_model.runtime --root <existing-root> --abandon-recovery <task-id> --owner <stored-owner> --reason "<decision reason>"

This command requires explicit owner and reason; the owner string is checked
against the local stored identity. It is not authenticated external consent.
Abandonment is a durable terminal disposition with prior status/result and
original assignee retained, decision abandon_without_replay and
outcome_verified=false. It does not mark completion, prove failure, reverse
side effects, release dependent tasks, or automatically run anything. An
identical disposition is idempotent; a different decision cannot replace it.
A running claim or existing completed/failed terminal outcome cannot be
abandoned. If persistence fails, the unresolved state remains and new cycles
still refuse. An orphan writer marker still needs separate explicit recovery
after confirmed process exit; this command cannot clear it.

Read-only inspection exposes abandoned_without_replay, prior state and the
local-owner match, without inferring evidence. A structurally rehashed but
foreign-owner disposition is rejected on runtime reopen and flagged by the
read-only inspector. Old versions lacking the abandoned state must not write
an upgraded snapshot. All decisions remain trusted-local metadata, not
authenticated human identity, guaranteed cleanup, external effect status,
distributed orchestration or exactly-once execution. A completed task with
missing evidence remains its historical recorded outcome and is separately
reported by reconciliation inspection; this change does not make external
effect or cross-file transaction guarantees. No physical or external provider
action is qualified; no independent acceptance.

All 123 IDs and statuses remain intact. Eight exact fixture tests supplement
existing partial GEN-REQ-0062-08.
