# Genesis Model — AI handoff TODO list (2026-12-23)

## Built/tested (77 local foundation tests)
- `communication_bridge.py` (12 tests): ATSM, MCP, A2A, FIPA-ACL, KQML, AgentSpeak, Gobble spec-gated, loopback bus.
- `identity.py` (5), `memory_layers.py` (4), `lowbit_codec.py` (5), `organism_sim.py` (4), `coordination.py` (4), `world_sim.py` (4), `platform_services.py` (7).
- `advanced_sim.py` (8): LIF connectome, event-driven STDP, normalised GPE-inspired field, virtual nano swarm — all SIMULATED, deterministic snapshots.
- `metacognition.py` (5), `lowbit_layers.py` (4), `hybrid_memory.py` (5), `agent_approval.py` (5), `hive_knowledge.py` (5): calibration/abstention/contradiction, ternary/binary/4-bit quantisation primitives, GraphRAG-style hybrid memory, owner approval tokens/hard invariants, SQLite knowledge graph with Obsidian/Graphify ingestion + build traces.
- CI green at `13d63e4`; next docs commit triggers fresh CI.

## Next (highest priority)
- [ ] Production trained Genesis weights + CUDA runtime; current code is architecture/tests only.
- [ ] Native audio/speech/video runtime; vision tower real training; multimodal data pipeline extensions.
- [ ] BitNet/ternary real model integration + reproducible benchmark using original halving experiment data (historical 0.733 b/w claim remains unverified).
- [x] Vector/hybrid GraphRAG retrieval substrate (`hybrid_memory.py`, feature-hash embeddings + graph expansion; no trained embedding model claimed).
- [x] Hive knowledge graph integration (`hive_knowledge.py` + `docs/GENESIS_HIVE_INTEGRATION.md`; live ingest 12 notes + 721 Graphify symbols + 974 links).
- [ ] Trained embedding model / external vector database integration (licence review required).
- [x] Agent approval hook (`agent_approval.py`: one-time owner tokens, hard invariants, hash-chained audit).
- [ ] Implement live network transport adapters only after security review.
- [ ] Build remaining GMR feature backlog from audit; do not mark registry entries implemented without tests.
- [ ] Owner-supplied Gobble grammar required before implementing Gobble adapter conformance.
- [ ] Apply estate Decentralised Data Policy (`DECENTRALISED_DATA_POLICY.md`): all persistent app/project data on-chain or Nostr; private data encrypted; no central app DB.
- [ ] Apply estate Governance/Compliance policy (`GOVERNANCE_AND_COMPLIANCE.md`): restricted/standard/unrestricted + KYC/no-KYC modes, consensus gating and hard invariants; legal rule packs/KYC provider pending.
- [ ] Apply estate onboarding/Network ID policy (`ONBOARDING_AND_NETWORK_ID.md`): unique AI permit at username + OS ID + government-ID commitment -> Network ID required only for payments; browser/everyday not required; real KYC/provider, attestation and legal review pending.
