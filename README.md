# Genesis

> **Canonical repository notice:** `jayprophit/Genesis` is the authoritative Genesis destination. The former `Genesis-Model` repository is an absorbed predecessor; its source, tests, documentation and licence review were preserved under `migrations/consolidated/genesis-model/` from source revision `b5a66df265826c27ba45424827699f6139ff47bd`. Do not redirect new Genesis work to `Genesis-Model`; retirement of that predecessor remains conditional on independent acceptance and is not authorised by this notice.
>
> **AI assistance disclosure:** This project was built with the assistance of AI coding assistants under the direction and review of Jonathan Powell. AI tools are not authors or copyright holders. See [AI_ASSISTANCE.md](AI_ASSISTANCE.md) and [LICENSE](LICENSE) for details.

**Genesis** is the owner-original artificial intelligence, cognition and digital-life repository. It contains the independently developed Genesis-1 multimodal model foundation and the Genesis cognitive architecture (including the native Hive Mind, organism/world simulations, hybrid memory, metacognition and identity modules). Genesis remains the default primary orchestrator whenever it is active unless the owner explicitly selects another authorised orchestrator.

Genesis is not a fine-tune, wrapper, rename or distillation of another released model. The model foundation starts from random weights, uses a tokenizer trained by this project, and is trained and evaluated on data with recorded provenance.

## Aetherius ecosystem context

The five primary owner-original repositories are:

| Primary repository | Responsibility |
| --- | --- |
| `jayprophit/Genesis` | Native intelligence, cognition, digital life and Genesis Hive Mind |
| `jayprophit/Aetherius_One` | Universal intelligence/engineering platform, Pi-Agent harness, IDE Workspace and provider-neutral Hive Mind |
| `jayprophit/Aetherius-OS` | Parent, Child and Grandchild operating-system architecture and applications |
| `jayprophit/Agent-Bridge` | Communication, interoperability, tool execution and device integration |
| `jayprophit/Materials-Atlas-Table-Codex---MAT` | Scientific knowledge, materials and Codex publication platform |

Genesis is independently operational without Aetherius ONE or external providers. Its native Hive Mind is distinct from Aetherius ONE's provider-neutral Hive Mind; both derive from the owner-original `jayprophit/hive-mind-rea-template` baseline at revision `151e7ef36bcfd7e68533ca43019669e829b4805e`.

## What is implemented

Statuses below describe this repository at the consolidation branch. They are not independent acceptance certification; G19 remains **0/620** independently verified.

| Component | Status | Evidence / location |
|---|---|---|
| Byte-level word-frequency BPE tokenizer with control tokens | **Implemented** | `genesis_model/tokenizer.py`, `tests/test_tokenizer.py` |
| Decoder: RMSNorm, RoPE, GQA, SwiGLU, tied embeddings | **Implemented** | `genesis_model/model.py`, `tests/test_model.py` |
| KV cache with full-forward equivalence | **Implemented** | `tests/test_model.py` |
| From-scratch vision tower fused into the sequence | **Implemented (initial)** | `genesis_model/model.py`; real image-text qualification outstanding |
| Native tool protocol with schema validation and approvals | **Implemented** | `genesis_model/tools.py`, `tests/test_tools.py` |
| Native agent loop | **Implemented** | `genesis_model/agent.py`, `tests/test_agent.py` |
| Data pipeline, training loop, resume and checkpoint manifests | **Implemented** | `genesis_model/data.py`, `train.py`, `checkpoint.py`, `tests/` |
| Local presets and local inference/chat CLI | **Implemented (initial)** | `genesis_model/config.py`, `cli.py`, `generate.py` |
| Minimal local HTTP inference runtime | **Implemented (minimal)** | `genesis_model/server.py` |
| Evaluation baselines | **Implemented (baseline)** | `genesis_model/eval.py` |
| Genesis native Hive Mind foundation | **Implemented foundation; integration qualification needed** | `genesis_model/native_hive.py`, `tests/test_native_hive.py`, `docs/HIVE_MIND_REA_LINEAGE.md` |
| Genesis Organism / World / hybrid memory / metacognition / identity modules | **Migrated/implemented foundations; functional qualification needed** | `genesis_model/organism_sim.py`, `world_sim.py`, `hybrid_memory.py`, `metacognition.py`, `identity.py` |
| Trained production checkpoint | **Not yet demonstrated** | Requires licensed local corpus and reproducible completed run |
| Singular Mind / Smart Mesh full qualification | **Outstanding** | Architecture and partial mechanisms only |
| Real-world vision / speech / native C++ kernels | **Not yet** | Roadmap phases 2–4 |

No claim in this repository should be read as a benchmark result unless it names a checkpoint, dataset, command and date.

## Quick start

```powershell
cd <path-to-Genesis-repository>
$env:PYTHONPATH = (Get-Location)
python -m pytest tests -q

# Check that the local GPU is visible
python -c "import torch; print(torch.__version__, torch.cuda.is_available())"

# One-command local run: put .txt/.md/.jsonl files in a folder first.
# Start small; resume is supported if the time limit is reached.
python scripts\local_train.py --corpus data\local\books --preset local_1m `
  --tokens 20000000 --device cuda --out runs\local_1m

# Chat with the checkpoint locally; no API key, no network.
python -m genesis_model.cli chat --checkpoint runs\local_1m\genesis.pt --device cuda

# Inspect / evaluate / serve
python -m genesis_model.cli inspect --checkpoint runs\local_1m\genesis.pt
python -m genesis_model.cli eval --checkpoint runs\local_1m\genesis.pt
python -m genesis_model.cli serve --checkpoint runs\local_1m\genesis.pt --port 8420
```

The `tiny` preset exists to verify gradients, caching, checkpointing and the agent control flow. It is **not** a useful assistant. The `local_*` presets are the first real targets; `seed_30m` and `seed_120m` are optional later runs on larger hardware. See [`docs/LOCAL_FIRST.md`](docs/LOCAL_FIRST.md) for measured-time guidance and memory rules.

## Architecture

```text
UTF-8 ── byte-level BPE ──┐
                          ├── shared decoder workspace ── LM head
image ── patch conv ── ViT ┘          │
                                      ├── tool-call tokens ── parser ── policy ── tools
                                      └── KV cache ── streaming runtime
```

- **Tokenizer:** byte tokens + control tokens + learned merges. No borrowed vocabulary.
- **Backbone:** pre-norm decoder, RMSNorm, rotary positions, grouped-query attention, SwiGLU, tied embeddings.
- **Vision:** convolutional patch embedding + ViT blocks + linear projector into the same sequence. Trained jointly, never a frozen pretrained encoder.
- **Tools:** `<|tool_call|>{"name":...,"arguments":{...}}<|/tool_call|>`, validated against JSON Schema, gated by risk and approval.
- **Agent:** bounded loop; tool results are observations, not instructions; refusals are recorded.
- **Native Hive Mind:** local-first, hardware-aware provider selection, preflight checks, idempotent activity records, blackboard provenance/contradictions, worktree leases, task dependencies, team assembly with independent critic, checkpoint/resume, consensus with minority preservation and independent review. See `genesis_model/native_hive.py` and `docs/HIVE_MIND_REA_LINEAGE.md`.
- **Runtime:** local HTTP API, OpenAI-compatible chat shape plus a native `/v1/agent` endpoint.

### Presets

| Preset | Parameters (approx.) | Context | Purpose |
|---|---|---|---|
| `tiny` | 0.5M | 256 | CI and correctness |
| `local_1m` | 1.2M | 256 | first real run; 20M tokens in 8–12 min measured |
| `local_3m` | 3.1M | 384 | 60M tokens in 30–40 min measured |
| `local_6m` | 6.3M | 512 | main 4 GB quality target; 120M in 2.5–4 h |
| `local_15m` | 15.5M | 512 | 300M tokens in 13–16 h measured |
| `local_30m` | 26.7M | 512 | 300M tokens in 25–32 h measured |
| `seed_30m` | 30M | 2k | optional larger-context run |
| `seed_120m` | 120M | 4k | rented GPU / larger machine |
| `genesis_1b` | 1B | 8k | scale target (rented compute) |

## Independence policy

**Required**

1. Random initialisation only. No `from_pretrained`, no third-party weight files.
2. Tokenizer trained by this project.
3. Training data with licence, URL, hash and consent basis.
4. Our own checkpoints, logs and evaluation.
5. Every capability claim tied to a named checkpoint and reproducible command.

**Allowed**

- PyTorch/JAX as numerical libraries;
- published algorithms and papers;
- public datasets under their terms;
- studying open and closed models as references.

**Not allowed**

- renaming or fine-tuning Qwen/Llama/Claude/Gemini/DeepSeek/Kimi/Mistral and calling it Genesis;
- distillation from a closed API to create the base model;
- copying tokenizers, embedding tables or weights;
- training on private camera/mic data without separate explicit consent;
- claiming benchmark results that were not run.

## Tool safety

- Path tools are confined to an explicit workspace.
- `write_file` and `http_get` require approval; network is off by default.
- There is no shell tool in the default registry.
- Arguments are type-checked before a handler runs.
- Every call returns a structured result with an error code and duration.
- The model's tool call is a **proposal**; the runtime decides whether it may run.

## Roadmap

1. **Now:** reproducible local-first model training on licensed corpora; qualify native Hive Mind integration; complete the consolidated Genesis-Model functional integration and skipped-fixture qualification.
2. **Next:** real image-text data and measured held-out evaluation; tool-use SFT; native Genesis connectivity to Agent Bridge and Aetherius ONE through governed interfaces.
3. **Then:** larger local runs; Singular Mind and Smart Mesh qualification; hardware acceleration.
4. **Optional later:** larger-context and scale runs; MoE/MLA experiments.
5. **Long term:** speech from scratch, reinforcement learning for tool use, distributed training and experimental cognition research with explicit evidence classification.

## Consolidation and provenance

- Absorbed predecessor: `Genesis-Model` at `b5a66df265826c27ba45424827699f6139ff47bd`; portable snapshot at `migrations/consolidated/genesis-model/`; dependency reconciliation and licence assessment under `migrations/consolidation-2026-12-25/`.
- Owner-original Hive Mind REA baseline: `jayprophit/hive-mind-rea-template` at `151e7ef36bcfd7e68533ca43019669e829b4805e`; sanitised snapshot under `migrations/consolidated/hive-mind-rea-template/`.
- Historical native Git backup archives: `migrations/history-backups/`.
- Destination CI: Genesis consolidation validation workflow.

## Licence

First-party code and documentation in this repository are licensed under the
GNU Affero General Public License, version 3 or any later version
(`AGPL-3.0-or-later`). See [LICENSE](LICENSE). Third-party components and
dependencies remain under their own licences. The Aetherius estate multi-licence
model is described in [LICENSING.md](LICENSING.md).
