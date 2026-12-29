# Local communication fixture integrity

Base: 86af73e961f7459fefd51e54135056836df80dfb.

The nine added regression methods, executed with the exact unchanged
communication and runtime modules, produced 27 assertion failures and one
error. Confirmed defects include nonfinite or ambiguous JSON encodings,
silently coerced metadata, runtime replacing falsey invalid payloads, caller
payload aliasing, arbitrary truthy gate returns granting delivery, queued
messages delivered after revocation, a mutable pending queue with evictable
message identity, callback mutation of routing/audit metadata, and gate errors
escaping as exceptions.

The local loopback bus now validates finite typed bounded canonical JSON
and typed identity/time/approval metadata, preserves legitimate empty objects,
and isolates caller/gate/handler snapshots. Only explicit boolean decisions
(or a PolicyDecision with an actual boolean) authorize. Queued messages are
re-evaluated at dispatch; denied ones are removed and recorded. Pending IDs
are protected from bounded completed-cache eviction, and conflicts compare
the originally submitted whole-envelope digest. Offline capacity is bounded
and preserved during reentrant local flushes. Submitted status must be
proposed; delivered copies report sent. The fixture's existing protocol adapter
round trips continue to pass.

This is a trusted in-process, single-thread fixture only. Neither payload nor
whole-envelope hashes authenticate sender identity, approval, provenance or
truth. No network transport, encryption, persistence, multi-thread delivery,
remote authorization, live provider or external execution is qualified.
Completed IDs can be reused after bounded cache eviction; exactly-once
delivery is not claimed. Explicit callbacks are trusted code and may have
their own side effects. Gobble grammar remains owner-spec-gated; other
language adapters retain their existing fixture scope rather than claiming
protocol conformance.

The full local stdlib CI now actually runs the communication module's 21
tests and triggers for source and test changes. All 123 registry IDs and statuses
remain unchanged: no precise atomic registry requirement justifies a new
completion claim. Existing cognitive/identity/virtual evidence retains
its separate scope; independent acceptance remains false.
