# Local approval policy integrity

Base: d4e28d59f1f030801cba1374a87f015ea3fd3952.

Four new tests executed against the exact unchanged approval module produced
13 assertion failures and one error. The concurrent one-token test already
passed on the baseline; it is retained as positive concurrency coverage, not
claimed as a reproduced baseline race. A returned mutable token could be
rescaled to another request, extended past expiry or reset after consumption.
Public policy dictionaries could replace requests and change the owner or
capability configuration. Boolean/floating/nonfinite TTLs and a backwards
clock could weaken expiry.

The returned request and token receipts are detached immutable snapshots.
Observed token consumption is available by rereading hook.tokens; a previously
returned receipt does not become a live reference. Owner IDs are an immutable
set, request/token dictionaries and agent maps are detached copies, and
capability grants/revocations use explicit local owner-checked methods.
Existing virtual-card and capability-revocation tests were updated to use these
methods, not weakened. Clock and TTL are integer logical ticks, and the clock
is nondecreasing. The per-hook lock serializes policy state operations and
token consumption, including 40 concurrent attempts at the same token.

This is a trusted-local policy simulation. Owner strings are not authenticated
principals; callable registration remains a trusted setup operation. There is
no protection against arbitrary code accessing private attributes, no durable
or distributed token store, no real payment/chain/physical actuation and no
external Agent-Bridge authority. The hash chain remains local structural
tamper detection, not independently anchored custody. Single-use is per token,
not a promise of exactly-once external execution or a lifetime limit on
separately issued tokens. Registry rows and statuses are unchanged; no
independent acceptance is claimed.
