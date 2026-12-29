# Section 45: scoped local approval-policy qualification

This is partial functional evidence for three existing atomic requirements, not
implementation or independent acceptance of the whole requirement. Source IDs
remain in registry/requirements/shard-0001.json. No third-party service, payment,
actuation, or execution runs through this test; AgentApprovalHook is explicitly
an in-memory local policy simulation, not the production agent entry point.

| Requirement | Mapped surface | Qualified subcriterion | Remaining work |
|---|---|---|---|
| GEN-REQ-0045-04 | genesis_model.agent_approval.AgentApprovalHook.evaluate | An explicitly declared absent/revoked capability is denied across risk levels, prior to consuming an owner token. | Bind every actual action to a trusted capability catalogue and enforce at proposal and execution. |
| GEN-REQ-0045-07 | genesis_model.agent_approval.AgentApprovalHook.request / evaluate | Noncanonical action IDs cannot evade named risk or invariant classification; high-risk requests still require owner token. | Integrate rapid action proposals with the trusted runtime, including durable audit and execution denial. |
| GEN-REQ-0045-11 | genesis_model.agent_approval.AgentApprovalHook.approve / evaluate | Owner approval does not override missing capability or hard invariant; request identity is immutable after creation. | Real governance verdict binding, durable authority and independently verified consequential-action refusal. |

Baseline: three added regression methods produced five failing assertions
(including three noncanonical action IDs). The fourth regression checks immutable
request fields. The qualified targets are the nine methods in
tests/test_agent_approval.py, now included in the stdlib registry CI gate.
The risk classification still depends on canonical actions and an explicit
capability when supplied. The caller is not a trusted production authority.
This document does not change the registry's audited or accepted count.
