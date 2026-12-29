# Genesis runtime single-root writer integrity

Base: 084bcbe0346657905641b814c9733732671238f0.

The actual pre-fix local runtime permitted two instances on one root. Two
synthetic ingests both returned graph ID g-0001. Closing both left two durable
SQLite memory rows but only one graph record, the later instance's observation.
Four added regression methods fail against the unchanged base.

A cooperating runtime now atomically claims its local root via a directory
marker before reading snapshots, holding it until close. A second instance,
including a separate Python process, fails closed before opening the root.
Constructor failure releases its own claim, repeated close is idempotent, and
durable ingest, workspace tool entry, graph link, Ghost observation and save
refuse after closure or loss of the held directory identity. The owner removes
only its matching claim and does not remove a replacement marker.

This is a cooperative trusted-local single-writer protocol. An abandoned
marker after abrupt process loss deliberately blocks subsequent opens; no
automatic stale-lock removal is attempted. Explicit recovery requires
confirming that no writer is alive and validating the existing state before
removing the abandoned marker. The marker does not protect against older
runtime versions, noncooperating code, direct SQLite access, a shared injected
memory store across roots, hostile same-user filesystem modifications,
distributed filesystems or same-instance multithreading. Normal close releases
the claim even on save failure, while the existing cross-file partial-write
risk remains; no crash-consistency, host-loss recovery or authenticated
external identity is claimed. Existing 123 requirement IDs and statuses remain
unchanged; four exact local citations strengthen partial GEN-REQ-0062-08.
Independent acceptance remains false.
