# Genesis Master Architecture (scope reconciliation)

Status: **target architecture + current implementation map**; not a claim of completed implementation.

## Layers
1. **Substrate** — local GPU/CPU compute, immutable model checkpoints, datasets, reproducible training/eval artifacts.
2. **Model subsystem (Genesis-Model absorbed)** — tokenizer, dense/MoE/multimodal model research, training, inference, evaluation, safety filters.
3. **Organism Kernel (target)** — identity continuity, persistent memory, interoceptive/allostatic state, resource regulation, recovery, graceful degradation, non-bypassable physical safety kernel.
4. **Cognition** — reasoning, metacognition, planning, causal experimentation, decision-making, creativity, learning loops.
5. **Knowledge** — GraphRAG/KAG/CAG/vector/graph/hypergraph stores with evidence classification.
6. **Orchestration** — native Hive Mind, Singular Mind, Smart Mesh, tool execution, Agent Bridge interfaces.
7. **Embodiment** — voice/avatar/robotics/sensors/virtual worlds (Genesis World); body is replaceable, identity persistent.
8. **Governance and ethics** — Epistemic Constitution, rights/duties, precautionary status ladder, vulnerable-person/power-asymmetry safeguards, procedural fairness.
9. **Lifecycle/hierarchy** — Parent/Child/Grandchild releases; autonomous missions; recovery; negative results retained.

## Boundaries
- Models are replaceable components behind the organism identity boundary.
- Agent Bridge is an interoperability boundary, optional for local operation.
- External providers are add-ons; none redefine the organism.
- Claims stay separated by evidence class; theory-inspired/experimental mechanisms are flagged.

## Implemented today
`genesis_model/` package + scripts/tests/configs/evidence docs; see `docs/EVIDENCE.md`, `docs/GENESIS_STATUS.yaml`, `docs/heldout_local_1m_clean.json`, `reports/`. Broader organism architecture independently unverified.
