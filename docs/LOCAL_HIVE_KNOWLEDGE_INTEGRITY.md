# Local Hive knowledge graph integrity

Base: `e26521d6145d908a721c6b4df7048e3d3cb866a9`.

Four new regression methods against the unchanged base produced seven assertion
failures and one error. These identified missing artifact IDs accepted as
"None", partial committed graph updates, ambiguous legacy node and build-stage
keys, Graphify link processing erasing explicit symbol metadata, and zero or
invalid weights being silently coerced.

The same tests pass with the candidate. Nested SQLite savepoints make build
trace and Graphify import operations atomic at the database level, including
updates to existing records. Legacy deterministic IDs are preserved: colliding
identities are refused instead of being migrated or silently overwritten.
Graphify link processing preserves existing symbol metadata and retains a real
zero weight. Invalid weights or nonfinite JSON properties are refused.

This is a local SQLite qualification, not independent acceptance, complete
GraphRAG implementation, source attestation or cryptographic artifact validation.
Obsidian import is unchanged in scope; existing corrupt records are not repaired
automatically. Build trace records are still mutable via explicit upsert, not
append-only evidence. No provider, network, financial or physical action was
qualified. No registry IDs or statuses are changed.
