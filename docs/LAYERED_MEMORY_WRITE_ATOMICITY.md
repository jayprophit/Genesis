# Layered memory local write atomicity

Base: a41aa5515479f8aaeb52cd9b90cb373e6c1d0c69.

Five new regression methods failed against the exact base memory module. Audit
failures left unfinished write transactions, allowing a later unrelated commit
to persist an otherwise failed mutation. A real two-connection SQLite
interleaving allowed a stale low-layer metadata edit to overwrite evidence
after the record was promoted into a protected layer. Public mutation calls
could also commit a caller-owned raw transaction.

Every public write now opens its own BEGIN IMMEDIATE transaction before
validation reads and includes the mutation, version and audit record before
commit. An exception rolls back all work belonging to that operation. This
serializes SQLite writer operations across connections, including protected
layer checks. Existing raw transactions are refused before starting a write,
preserving caller-owned transaction boundaries. Existing normal read, dedupe,
promotion, conflict, deletion and reopen semantics are retained.

The test suite uses disposable synthetic SQLite stores and explicit audit
failure injection; no private memory is accessed. This is one-database
transaction and evidence preservation, not full version history, externally
verified evidence, hostile-file protection, cross-store atomicity, host-loss
recovery, distributed locking or independent acceptance. The three existing
partial registry entries GEN-REQ-0052-09/-10/-11 gain exact scoped test
citations only; no IDs or statuses change.
