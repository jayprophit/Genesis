# Genesis — Persistent Artificial Intelligence and Digital Organism

> **Canonical direction (corrected 2026-12-25):** **Genesis is the canonical AI project.** `Genesis-Model` is a *subsystem* of Genesis and was absorbed into this repository. The previous "Superseded by Genesis-Model" notice is historical and incorrect; it is preserved verbatim in `docs/historical/README_SUPERSEDED_2026-12-23.md`.
>
> AI assistance disclosure: this project is built with the assistance of AI coding assistants under owner direction. All claims below distinguish intended scope from implemented and independently verified functionality.

## Run the agent

Install the package and inspect local agent-backend preflight indicators:

```bash
python -m pip install -e .
python -m genesis_model.cli doctor
```

For a remote OpenAI-compatible model, set `GENESIS_API_KEY` using your
environment's protected secret manager, then explicitly select its model and
HTTPS endpoint:

```bash
python -m genesis_model.cli agent \
  --api-compatible-model your-provider-model-id \
  --api-compatible-base-url https://api.openai.com/v1 \
  --task "Summarize this repository" \
  --workspace .
```

This mode sends the conversation and any retrieved workspace content to that
provider. It is read-only and does not provide shell execution, writes, or
audio/video. No provider, API key, or model weights are bundled. To run Genesis's
first-party model, supply an existing checkpoint with `--checkpoint`; the
checkpoint described in the model card is historical evidence and is not
included in this checkout. See [`docs/LOCAL_FIRST.md`](docs/LOCAL_FIRST.md) for
local-checkpoint, Ollama, and provider instructions. The doctor does not
validate a remote key, provider endpoint, or Ollama server response.

## Mission

Genesis is a persistent artificial intelligence and digital organism: identity, cognition, memory, learning, native models, embodiment and autonomous existence across models, devices and embodiments. It is not reduced to a chatbot, model-training repository or wrapper; the model subsystem is replaceable while the organism identity, memory and governance persist.

## Ecosystem relationships

- **Genesis** — native intelligence core (this repository).
- **Aetherius OS** — universal computing ecosystem and destination for OS/applications.
- **Aetherius ONE** — engineering, development and orchestration harness.
- **Agent Bridge** — authenticated tool, protocol and hardware interoperability.
- **Hive Mind** — shared agent communication bridge and local-first REA stack ([source](https://github.com/jayprophit/hive-mind)).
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

## Decentralized read-only integrations

The optional `genesis_model.decentralized` adapters expose bounded reads from
explicitly configured Nostr relays, EVM JSON-RPC endpoints, and an IPFS
gateway. Register only the networks the host intends to allow:

```python
from genesis_model.decentralized import DecentralizedConfig, register_decentralized_tools
from genesis_model.tools import default_registry

registry = default_registry()
register_decentralized_tools(registry, DecentralizedConfig(
    nostr_relays={"public": "wss://relay.example"},
    evm_rpc_endpoints={"sepolia": "https://rpc.example"},
    ipfs_gateway="https://gateway.example",
))
```

Pass the registry to `GenesisAgent` with `allow_network=True` only when the user
has enabled network access. The adapters never accept endpoints from model
arguments, do not sign or publish, reject HTTP redirects, and cap response
sizes. Nostr/IPFS content remains untrusted; event signatures and CID integrity
are not verified. Install the optional WebSocket client with
`pip install 'genesis-model[nostr]'` to use Nostr reads. No relay, RPC endpoint,
private key, wallet, or transaction capability is enabled by default.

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
- `docs/GENESIS_AGENT_COMPARISON.md` — current capability comparison, including DeepSeek V4 and documented build gaps
- `docs/LOCAL_FIRST.md` — local run modes, Ollama, and explicit remote-provider setup
- `docs/architecture/MASTER_ARCHITECTURE.md`, `docs/architecture/ARCHITECTURE_TREE.md`
- `docs/scope/COMPLETE_PRODUCT_SCOPE.md`
- `docs/GENESIS_PROJECT_ASSESSMENT_HANDOFF.md` and other handoffs in `docs/ABSORBED_CHATS_REGISTRY.md`
- `docs/historical/README_HISTORY_INDEX.md`, `docs/historical/GENESIS_MASTER_HANDOFF.md`

## Historical model README (preserved summary)

The full pre-correction Genesis model README is preserved in `docs/historical/README_SUPERSEDED_2026-12-23.md` and Git history. Model-layer docs include clean local presets (`local_1m` … `local_30m`), random initialisation, byte-level BPE tokenizer, dense decoder with RMSNorm/RoPE/GQA/SwiGLU/tied embeddings, joint vision tower, native tool calls, bounded agent loop, HTTP runtime, local-first training/evaluation/held-out overlap checks recorded under `docs/` and `reports/`.

## Status

Scope preserved; implementation and qualification incomplete. Independent acceptance: 0 confirmed decisions for Genesis requirements in the current registry snapshot. See Aetherius_One `programme/review-packages` and `PROGRAMME_STATE.json` for evidence status.
