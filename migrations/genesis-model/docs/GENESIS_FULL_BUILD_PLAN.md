# Genesis — unified full-build plan (Model + Organism + Human)

**Recorded:** 2026-12-22 · **Status:** PLAN, not completion · Owner direction + measured facts
This turns the direction "Genesis, Genesis-Model, Genesis-Human are one build with all training data, benchmark tests including HLE, and visual/content/sound/no-context/other learning in one system" into a phased plan with honest gates.

## 1. What exists today (measured, not claimed)

| Part | Where | State |
|---|---|---|
| **Model layer** — from-scratch PyTorch transformer, own BPE tokenizer, KV cache, vision tower, `<|tool_call|>` protocol, agent loop, training loop + resume, local HTTP runtime (`/v1`), eval (bpb/tool-format/throughput) | `Genesis-Model` (`genesis_model/`, 5.4k LOC Python, 10 test files, docs) | **Implemented + unit-tested locally**; real locally-trained checkpoint `local_1m_clean`: 1,217,664 unique params, 2,441 steps, 19,996,672 tokens, text_ce 3.4716 on GTX 1050 Ti; held-out bpb 1.638 / ppl 32.05, zero digest overlap. **No production-scale checkpoint, no multimodal training run, no benchmark suite beyond bits-per-byte.** |
| **Organism layer** — identity, memory, lifecycle, authority, tool execution | `Aetherius-OS/kernel/Genesis` (C++ ~53 TUs, 23 test TUs reported in Genesis-Model docs) | Exists in Aetherius-OS; `IModelRuntime` seam to the model layer **unwired**. |
| **Human layer** — canonical avatar, voice, 3D embodiment | Agent-Bridge avatar creator + Three.js/GLB (v0.8 verified in browser on Windows); IDE `genesis-ui` is a labelled placeholder (`data-live="false"`) | Scattered; **no canonical Genesis Human build**. |
| **Duplicate** | `Genesis` repo = byte-identical copy of `Genesis-Model` | Must be resolved: one build graph, no duplicate authority. |
| **Data** | `Genesis-Model/data/` (Gutenberg 59 files ~43 MB plan, manifests), `docs/DATASET_REGISTRY.md` | Text-only corpus in planning; no vision/audio corpus; no licence-cleared HLE-scale dataset. |

## 2. What "one build" means

A single repository/build graph (suggested: `Genesis`, with `Genesis-Model` either folded in or pinned as a package) with three packages and one shared contract:

1. `genesis-model` — weights, tokenizer, training, inference runtime (Python/PyTorch now; C++/CUDA kernels later).
2. `genesis-organism` — C++20 identity/memory/lifecycle/authority, importing the model through the `IModelRuntime` interface (no second model implementation).
3. `genesis-human` — canonical avatar (3D GLB/WebGL), voice (STT/TTS), expression/lip-sync, embodiment adapters (web/iPad/desktop first; Swift/Kotlin wrappers later).

One build/test graph, one version tag, one evidence ledger (`MODEL_CARD`, `EVIDENCE.md`, `GENESIS_STATUS.yaml`). `Genesis-Model` history preserved; no silent content loss.

## 3. Learning modalities (all in one system)

| Modality | Data | Training path | First honest gate |
|---|---|---|---|
| **Content/text** (incl. code, structured data) | Licence-cleared corpus with URL/hash/consent manifest | Tokenizer + LM next-token; SFT | Held-out bpb/ppl + zero overlap (already proven at 1.2M) |
| **Visual** (image/caption) | Licence-cleared image-text pairs | ViT-style patch tower fused in the same sequence (code exists; never trained) | Gradient/shape tests pass; first trained vision checkpoint with held-out caption loss |
| **Sound** (speech/audio) | Licence-cleared audio + transcripts | New audio encoder + decoder tokens (does not exist yet) | Audio tokenizer + ASR/TTS eval harness |
| **No-context / no-content learning** | synthetic tasks, in-context vs no-context ablations, blank-context baselines | Explicit no-context control suite | Documented ablation results, not a claim |
| **Tool / agent learning** | `<|tool_call|>` trajectories with schema + results | Tool-use SFT on the existing native protocol | Tool-format accuracy on held-out tasks (code path exists) |
| **Multimodal instruction** | mixed text+image+audio SFT | Joint SFT after modality encoders exist | Held-out loss + per-modality eval |

Rule (identity policy in `README.md`): random initialisation, own tokenizer, own data manifest; no renamed fine-tunes of other models; external closed models only reachable as tools via Agent-Bridge.

## 4. Data programme

- **Manifest first:** every source records licence, URL, SHA-256, size, consent/basis; no corpus enters training without a manifest entry.
- **Corpora needed:** open text (Project Gutenberg, OpenAlex abstracts where licensed, public-domain/CC code, Wikipedia dumps under CC-BY-SA), image-text (CC/PD, e.g. public-domain museum/encyclopaedia sets), speech (public-domain/CC licensed speech + transcripts).
- **Gated benchmarks:** HLE (Humanity's Last Exam) is gated on Hugging Face — the owner must accept its terms with an HF token; the harness can only *call* it, never silently download it.
- **Storage:** 100 GB–1 TB class for real multimodal training; watch phone/CI limits — lives on a GPU box/VPS, not in git.

## 5. Benchmark & evaluation programme

| Tier | What | When it is valid |
|---|---|---|
| T0 unit correctness (existing) | pytest: tokenizer round-trip, KV=full-forward equivalence, gradients, resume, tools, agent | Now (needs PyTorch; run in CI/Crabbox/GPU box) |
| T1 held-out own-data | bits-per-byte, perplexity, zero-overlap digest proof | Now (`local_1m_clean` done) |
| T2 standard benchmarks | MMLU / ARC / HellaSwag / GSM8K / HumanEval / WinoGrande via a reproducible harness | Only once a checkpoint is large enough to be meaningful; requires licence for each dataset |
| T3 multimodal evals | captioning (CIDEr/BLEU), VQA, ASR WER, TTS intelligibility | Once vision/audio training exists |
| T4 HLE | Humanity's Last Exam via licensed HF dataset + official scoring | HLE is frontier-scale: a 1.2M-param model cannot pass it. Evaluate honestly and report the score whatever it is; no cherry-picking |
| T5 agent/tool evals | tool-format validity, task completion on an offline benchmark | With the native tool protocol |

Benchmark numbers are published only with: checkpoint hash, dataset version, exact command, date, hardware, and pass@k / scoring method. A test that always passes is not evidence — every benchmark harness must be validated against known-wrong answers.

## 6. Compute & cost reality

| Target | Params | Data | Hardware | Cost |
|---|---|---|---|---|
| `local_1m`–`local_30m` | 1.2M–26.7M | 20M–300M tokens | GTX 1050 Ti 4 GB (measured) | £0 (owner machine) |
| `seed_30m`/`seed_120m` | 30M/120M | 2B–20B | 1× 24 GB GPU / rented | owner-approved |
| Genesis-2 class (benchmark-capable, HLE meaningful) | 1B+ | 100B–1T tokens | 8–16× H100 class | order $1k–$10k+/run — **owner approval and budget required** |

Nothing in this plan buys compute. GitHub Actions hosted runners are CPU-only; PyTorch here runs on CPU for tests only. A GPU box or approved remote compute is the hard prerequisite for any trained multimodal/HLE experiment.

## 7. Phased delivery (recommended)

- **G0 — unify (no compute):** one repo/build graph for Model+Organism+Human; retire the duplicate `Genesis` copy; write the `IModelRuntime` contract; put PyTorch tests in CI on CPU (or a GPU box) so `pytest tests` is real again.
- **G1 — data & eval harness:** corpus manifest tooling; benchmark runners (T1–T5) with dataset licence checks and "wrong-answer self-test"; audio/video data schema.
- **G2 — text scale-up:** `local_3m→local_30m` real runs on the 1050 Ti with held-out report + first honest model card.
- **G3 — vision, then audio:** train vision tower on licensed image-text data; add audio encoder/tokenizer + ASR/TTS evals.
- **G4 — organism wiring:** C++ organism consumes the model runtime; identity/memory/tools loop end-to-end.
- **G5 — human:** photoreal 3D avatar + voice + lip-sync wired to organism/model; web first, then iOS/Android wrappers (owner signing).
- **G6 — benchmarks incl. HLE:** run the full suite on the largest owner-approved checkpoint and publish the real scores.

## 8. Blockers that only the owner can clear

1. GPU compute budget (rented GPU/VPS) — for anything beyond the 1050 Ti.
2. Hugging Face token + accepting gated dataset terms (HLE) and confirming licences for chosen corpora.
3. Apple signing identity (iOS) and Android signing key — for native Human apps.
4. Decision on repo unification: fold `Genesis-Model` into `Genesis` (recommended) or make `Genesis` the umbrella with `Genesis-Model` as a subpackage; either way one build graph.

## 9. Non-negotiables

- No fabricated benchmark results, no "HLE score" without a real run; report real low scores.
- Ternary/quantum stay SIMULATED; no borrowed weights/tokenizers.
- Model cards state params, tokens, data manifest, hardware, command, date.
- £0 spend unless the owner explicitly approves a GPU budget.

## 10. Hardware ladder — low-end first (owner direction, 2026-12-22)

The model family is built **bottom-up**: it must first run well on low-end CPU devices (phones, tablets, Raspberry Pi, laptops), then a 4 GB GTX 1050 Ti, then larger desktops and rented GPU nodes. Scaling up is only allowed after the tier below is measured and honest.

| Tier | Target devices | Model size | Precision / runtime | Hard gate (must be measured, not claimed) |
|---|---|---|---|---|
| **M0 — phone/tablet CPU** | iOS/iPadOS, Android, Raspberry Pi (arm64) | tiny–local_1m…local_3m | int8/int4 quantized weights, own C/C++ CPU runtime (NEON/AVX2), ≤ 300 MB RAM | tokens/s, peak RAM, cold-start, battery/thermal on a real device |
| **M1 — low-end laptop CPU** | 8 GB laptop, no GPU | local_1m…local_6m | int8 / fp32 CPU runtime | tokens/s and p95 latency on a named CPU |
| **M2 — 4 GB GPU (GTX 1050 Ti)** | owner's reference machine | local_1m…local_30m | fp16/fp32; measured 38–41k tok/s (1m) down to 3.1–3.4k tok/s (30m) for training | real training run + held-out bpb report + model card |
| **M3 — 8–24 GB desktop GPU** | desktop / single rented GPU | 30M–120M (`seed_30m`, `seed_120m`) | fp16/bf16, optional int8 | held-out benchmarks (T2), honest scores |
| **M4 — multi-GPU / rented cluster** | 1B+ scale, HLE-meaningful | Genesis-2 class | distributed | owner-approved budget only; HLE + benchmark suite |

Requirements this adds to G0–G6:
- **Quantized inference from day one**: export path from a trained checkpoint to int8/int4 weights with a reproducible command and accuracy delta measured (no accuracy claims without numbers).
- **Own CPU inference kernels (C/C++)** for ARM NEON and x86 AVX2 — no dependency on another project's runtime being called "Genesis"; a third-party tokenizer/runtime may only be used for cross-checking.
- **Per-tier benchmark script** (`M0`–`M4`): tokens/s, latency, RAM/VRAM, model size, device name — stored beside the checkpoint; mobile runs logged from the real Android/iPad device, not simulated.
- **Training stays from-scratch** and independent (no borrowed weights/tokenizers; no closed-API distillation). Small models learn from licensed data, not from another model's outputs.
- **Mobile delivery**: web/PWA first, then the quantized runtime inside the Human app (Swift/Kotlin wrappers later, owner signing).
- **No tier skipping**: a model is not advertised for M3/M4 until it exists and passes the M2/M1/M0 gates.

Cost of M0–M2 is £0 (owner hardware). M3+ requires explicit owner approval of any rental/GPU spend.

## 11. Tool execution authority — Agent-Bridge (owner direction, 2026-12-22)

**Agent-Bridge executes every tool call.** Genesis (model + organism + human) never runs a tool itself in production:

- The model emits a native tool-call proposal (`<|tool_call|>{...}<|/tool_call|>`) and a bounded *proposal* loop; the model's output is never an instruction to execute.
- **Agent-Bridge** is the sole tool-execution authority: schema validation, permissions/policy, approvals, workspace confinement, provider/tool routing, audit, recovery. It already implements the verified agent runtime (v0.8.1: 370-tool registry, approvals, checkpoints, `/v1` API, SDK).
- `genesis_model/tools.py` and `genesis_model/agent.py` stay as the **offline reference / integration seam** (used for unit tests, edge devices and demos when no Bridge is reachable). They are not the production tool path.
- The organism's C++ `ActionProposal` / `Authority` / `ToolExecutor` seam from `Aetherius-OS/kernel/Genesis` likewise proposes to Agent-Bridge and records the Bridge's decision; it does not get its own parallel executor.
- Any tool capability added for Genesis lands in Agent-Bridge (one registry, one policy, one audit ledger), not duplicated in Genesis.
