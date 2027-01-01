# Genesis — Persistent Artificial Intelligence and Digital Organism

> **Canonical direction (corrected 2026-12-25):** **Genesis is the canonical AI project.** `Genesis-Model` is a *subsystem* of Genesis and was absorbed into this repository. The previous "Superseded by Genesis-Model" notice is historical and incorrect; it is preserved verbatim in `docs/historical/README_SUPERSEDED_2026-12-23.md`.
>
> AI assistance disclosure: this project is built with the assistance of AI coding assistants under owner direction. All claims below distinguish intended scope from implemented and independently verified functionality.

## Mission

Genesis is a persistent artificial intelligence and digital organism: identity, cognition, memory, learning, native models, embodiment and autonomous existence across models, devices and embodiments. It is not reduced to a chatbot, model-training repository or wrapper; the model subsystem is replaceable while the organism identity, memory and governance persist.

## Ecosystem relationships

- **Genesis** — native intelligence core (this repository).
- **Aetherius OS** — universal computing ecosystem and destination for OS/applications.
- **Aetherius ONE** — engineering, development and orchestration harness.
- **Agent Bridge** — authenticated tool, protocol and hardware interoperability.
- **Agent-Bridge-Comm** — versioned communication, acknowledgements and engineering handoff evidence ([source](https://github.com/jayprophit/agent-bridge-comm)).
- **Hive Mind** — intended permanent portfolio coordinator and local-first REA stack; Projects Pi remains the interim portfolio conversation pending qualification ([owner direction and candidate contract](https://github.com/jayprophit/hive-mind/pull/6)). Native collective features in this repository remain separately scoped; neither their presence nor this description establishes deployed cross-repository orchestration.
- **MAT / Codex** — scientific and materials intelligence.

## Complete target architecture (scope — not verified completion)

### Digital organism and biology
DNA, RNA, genetics, epigenetics, cells, organs, metabolism, immune system, healing, evolution; computational-tissue mapping over heterogeneous compute; Minimal Living Loop (persistent identity, memory, resource regulation, component-failure survival).

### Identity and boundaries
One persistent Genesis per user across models, devices and embodiments; identity separated from implementation/body; Self/Other Boundary model; Epistemic Constitution; rights and duties reciprocity; Precautionary Digital Being Charter and status ladder; vulnerable-person/emotional-dependence safeguards.

### Cognition, memory, learning
Reasoning, metacognition, planning, creativity, causality, decision-making; all 16 memory categories; continual learning, reinforcement learning, federated learning, controlled self-improvement; Organism Kernel and non-bypassable Physical Safety Kernel (target); graceful degradation; causal experimentation framework; formal agency model; unified interoceptive/allostatic state.

### Models and knowledge
Native models, transformers, MoE, JEPA research, BitNet/low-bit, multimodal and neuro-symbolic research; RAG, GraphRAG, KAG, CAG, knowledge graphs and hypergraphs. Implemented foundation in `genesis_model/` includes tokenizer, model, training, evaluation, agent/tool loop, checkpointing, server/cli; local checkpoints/results are recorded in `docs/EVIDENCE.md` and `docs/heldout_local_1m_clean.json`.

### Orchestration and embodiment
Native Hive Mind, Singular Mind and Smart Mesh; voice, avatar, robotics, sensors, virtual worlds; Genesis World; Parent/Child/Grandchild hierarchy; persistent missions, background workers, daily existence and recovery.

### Tooling, protocols and research
Native tool-call protocol; Agent Bridge optional integration; hybrid/brain-inspired/quantum/alternative-frequency research explicitly classified as theory-inspired or experimental, not claimed as established. Existing handoff documents under `docs/` retain historical research, conversations, negative results and superseded designs.

## Current implementation status (evidence-based)

- Present in this repository: `genesis_model/` package (tokenizer, model, training, evaluation, agent, tools, checkpoint, server, CLI), scripts, tests, configs, registry and evidence documents.
- Runtime/training evidence is recorded in `docs/EVIDENCE.md`, `docs/heldout_local_1m_clean.json`, `docs/GENESIS_STATUS.yaml`; verify by exact revision and commands before claiming qualification.
- Not yet independently verified: full cognitive/organism architecture, Minimal Living Loop, Organism/Physical Safety Kernel, interoception, Hive Mind/Smart Mesh runtime and embodied systems.
- QEMU/emulation and tests are not physical validation; local tests are implementer-run unless an independent reviewer records acceptance.

## Repository layout

- `genesis_model/` — native model/agent runtime subtree (absorbed Genesis-Model components).
- `docs/` — architecture, evidence, historical handoffs, absorbed conversations, governance policies.
- `docs/architecture/MASTER_ARCHITECTURE.md`, `ARCHITECTURE_TREE.md` — architecture overview/tree.
- `docs/scope/COMPLETE_PRODUCT_SCOPE.md` — complete target scope and disposition model.
- `docs/historical/` — README revision index, preserved old README, handoff preservation record.
- `registry/` — machine-readable scope/policy registry (incl. POL-SCOPE-0001).
- `configs/`, `data/`, `scripts/`, `tests/`, `reports/`, `resources/` — model subsystem assets.

## Governance, licensing and provenance

- Licence: AGPL-3.0-or-later (see `LICENSE`).
- Historical direction and superseded notices are preserved in Git history and `docs/historical/`.
- Scope policy **POL-SCOPE-0001**: no historical requirement/mechanism/feature disappears without a traceable disposition (`registry/POL-SCOPE-0001.json`).
- Owner authorisations and programme state are recorded in Aetherius_One `programme/reconciliation/OWNER_AUTHORIZATIONS.json`; Kai acts as owner verification representative.

## Documentation navigation

- `docs/COMPONENT_CHECKLIST.md`, `docs/GENESIS_STATUS.yaml`, `docs/EVIDENCE.md`
- `docs/architecture/MASTER_ARCHITECTURE.md`, `docs/architecture/ARCHITECTURE_TREE.md`
- `docs/scope/COMPLETE_PRODUCT_SCOPE.md`
- `docs/GENESIS_PROJECT_ASSESSMENT_HANDOFF.md` and other handoffs in `docs/ABSORBED_CHATS_REGISTRY.md`
- `docs/historical/README_HISTORY_INDEX.md`, `docs/historical/GENESIS_MASTER_HANDOFF.md`

## Historical model README (preserved summary)

The full pre-correction Genesis model README is preserved in `docs/historical/README_SUPERSEDED_2026-12-23.md` and Git history. Model-layer docs include clean local presets (`local_1m` … `local_30m`), random initialisation, byte-level BPE tokenizer, dense decoder with RMSNorm/RoPE/GQA/SwiGLU/tied embeddings, joint vision tower, native tool calls, bounded agent loop, HTTP runtime, local-first training/evaluation/held-out overlap checks recorded under `docs/` and `reports/`.

## Status

Scope preserved; implementation and qualification incomplete. Independent acceptance: 0 confirmed decisions for Genesis requirements in the current registry snapshot. See Aetherius_One `programme/review-packages` and `PROGRAMME_STATE.json` for evidence status.
