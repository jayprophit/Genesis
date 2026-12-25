# Genesis Hive Integration (knowledge graph)

**Date:** 2026-12-23
**Module:** `genesis_model/hive_knowledge.py`
**Tests:** `tests/test_hive_knowledge.py` — 5 passed locally.

## What is implemented

`KnowledgeGraphStore` — SQLite-backed typed knowledge graph with:

- deterministic stable node IDs `gn_<sha256>` and edge IDs `ge_<sha256>`;
- idempotent node/edge upsert (properties/weights update instead of duplicate rows);
- typed relations and neighbour queries;
- `record_build_trace(build_id, stage, artifacts, model_outputs, evidence)` linking
  **build → stage → artifact → model output → evidence**;
- `ingest_obsidian_vault(path)`:
  - markdown notes with title/tags from simple frontmatter;
  - `[[wikilinks]]` → `links_to` edges;
  - unresolved links kept as explicit unresolved nodes;
  - deterministic/idempotent re-ingest;
- `ingest_graphify(graph.json)`:
  - Graphify node IDs → `symbol` nodes with metadata;
  - typed links (`relation`, `weight`, metadata) → graph edges;
  - missing endpoints auto-created;
- `stats()` node/edge/trace counts; file-backed or `:memory:` SQLite.

## Live verification against hive-mind data

Local run over `hive-mind/obsidian-vault` and
`hive-mind/graphify-out/graph.json`:

- Obsidian: **12 notes**, 0 wikilinks in the current vault;
- Graphify: **721 symbol nodes**, **974 typed links**;
- combined store: **738 nodes**, **979 edges**, 1 build-trace event.

This is a local bounded ingestion of the existing vault/graph export; it does not
modify hive-mind, run Graphify, call external services or execute LLM output.

## Honest limits

- SQLite local store, not a distributed graph database.
- Frontmatter parsing is intentionally minimal (no PyYAML dependency).
- The existing hive-mind `data/knowledge.db` has its own schema and was not
  overwritten; this store is the canonical contract for Genesis build→output traces.
- No embeddings or semantic search claimed; graph structure only.
