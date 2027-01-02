# Genesis neurocognitive module / core / plugin roadmap (derived reference)

> **Status: design reference with partial implementation.** Derived 2026-12-28 from the absorbed ChatGPT conversation "Chinese Robotics Platforms" (see `docs/GENESIS_CHINESE_ROBOTICS_PLATFORMS_HANDOFF.md` and the catalogue). The table distinguishes proposals from limited implementations; a prototype is not a qualified cognitive capability. Crosswalk registry tooling exists (`genesis_model/crosswalk.py`, `tests/test_crosswalk.py`, builder `scripts/build_crosswalk_registry.py`); check repository status for generated artifacts.
>
> Use this file together with `registry/NEUROCOGNITIVE_CROSSWALK.json` (produced by `python3 scripts/build_crosswalk_registry.py`) as the reference index: every module below names the crosswalk layers it serves, so `python3 -m genesis_model.crosswalk layer <layer>` lists the biological components it is meant to serve.

## 1. How to use the reference

```text
python3 scripts/build_crosswalk_registry.py                    # regenerate registry from the builder (341 entries, 24 layers)
python3 -m genesis_model.crosswalk stats                       # coverage by layer/class; implemented_fraction stays 0.0 until evidence exists
python3 -m genesis_model.crosswalk find hippocampus            # search human component, counterpart or AI technology
python3 -m genesis_model.crosswalk layer brain.subcortical     # all mappings in one layer
python3 -m genesis_model.crosswalk validate                    # schema / duplicate / taxonomy validation
python3 -m unittest tests.test_crosswalk                       # stdlib tests (no torch needed)
```

Rules carried over from the conversation and from repository policy: proposal != implementation; one biological component may map to many Genesis mechanisms and vice versa; every mechanism keeps its permanent ID, provenance, licence, fidelity target and evidence level; nothing imports third-party code/data without licence review; no change may disable safety or acceptance gates.

## 2. Cores (persistent, cross-cutting)

| ID | Core | Purpose | Serves crosswalk layers | Status |
|---|---|---|---|---|
| CORE-01 | Identity & Self-Model Core | persistent identity, autobiographical history, continuity across models/devices; versioned self-model | brain.sleep_consciousness, brain.subcortical, cognitive.functions(self) | PROPOSED |
| CORE-02 | Executive Cognitive Core | reasoning, goals, planning, metacognition, compute selection (metareasoning), model routing | brain.cortex, cognitive.functions | PROPOSED |
| CORE-03 | Memory & Knowledge Core | episodic/semantic/procedural/working/spatial/associative stores, consolidation, reconsolidation, forgetting, provenance | cognitive.memory | PROPOSED (memory_layers/hybrid_memory/hive_knowledge exist as partial surfaces) |
| CORE-04 | Predictive World Core | JEPA-style latent prediction, forward/inverse models, counterfactual simulation; deterministic-baseline comparison | brain.cortex(visual), brain.cerebellum, cognitive.functions(prediction) | PARTIAL (world_model/, JEPA prototypes + evidence) |
| CORE-05 | Neuromorphic Core | LIF/STDP abstractions, event-driven scheduling, virtual neural cores, plasticity rules, glia-inspired maintenance | brain.neuron, brain.neural_models, brain.plasticity, brain.glia | PARTIAL (advanced_sim.py toy simulators) |
| CORE-06 | Regulatory Core (artificial physiology) | homeostasis/allostasis, resource & budget accounting, clocking (circadian-like maintenance windows), endocrine-style slow signals | body.organ_systems, brain.neurochemistry, brain.oscillations | PROPOSED |
| CORE-07 | Affective & Social Core | appraisal, affect regulation, FACS expression, gaze, prosody, personality profile, theory-of-mind-style models (uncertain, never mind-reading claims) | affect.behaviour | PROPOSED |
| CORE-08 | Governance & Safety Core | permissions, approvals, sandboxed self-modification, rollback, attestation, independent verification gates | all layers (cross-cutting) | PARTIAL (agent_approval.py approval gate) |
| CORE-09 | Hive Mind / Orchestration Core | specialist agents, model selection, distributed inference, independent verification agents | all layers (cross-cutting) | PARTIAL (native_hive.py, coordination.py) |

## 3. Mechanisms and modules (bounded, independently testable)

| ID | Module / mechanism | Behaviour | Depends on | Serves layers | Acceptance (proposal) |
|---|---|---|---|---|---|
| MOD-01 | Crosswalk registry (`crosswalk.py`) | load/validate/query the Human-Brain/Body -> Genesis registry; honest coverage counters | stdlib only | all | DONE locally: 5 unittest tests pass |
| MOD-02 | Crosswalk builder (`scripts/build_crosswalk_registry.py`) | deterministic registry generation from curated tables | stdlib only | all | DONE locally (341 entries, 24 layers) |
| MOD-03 | Memory taxonomy adapter | map each memory layer module to the crosswalk memory classes; report gaps | CORE-03 | cognitive.memory | round-trip of 21 memory classes; unmapped list |
| MOD-04 | Neuromodulation signals | explicit modulatory channels (reward, alertness, inhibition, stress-load) as bounded scalars with decay, not emotion labels | CORE-05/CORE-06 | brain.neurochemistry | bounded state, deterministic given seed |
| MOD-05 | Plasticity guard | learning-rate/weight-change budgets, regression check before promoting learned changes | CORE-05, CORE-08 | brain.plasticity | learning cannot exceed budget; rollback tested |
| MOD-06 | Maintenance scheduler (glia-inspired) | periodic integrity checks, pruning of stale state, consolidation window | CORE-06 | brain.glia, brain.sleep_consciousness | runs are idempotent and cancellable |
| MOD-07 | Deterministic-baseline selector | choose deterministic rule over learned predictor when the rule wins on measured benchmark (conversation §2 evidence) | CORE-04 | cognitive.functions(prediction) | selector reports chosen mechanism + evidence pointer |
| MOD-08 | Tool/robotics adapter contract | vendor-neutral capability/safety contract (robot description, capability set, e-stop, permission boundary); adapters per vendor; no vendor code bundled | CORE-08 | body.organ_systems, brain.spinal_pns | contract schema + fake adapter test; real SDKs excluded |
| MOD-09 | Visual/auditory sensor contract | uniform sensor descriptor + event stream for cameras/mics/tactile/IMU; simulated sources first | CORE-04 | senses.eye, senses.ear, senses.human | simulated sensors drive a loop deterministically |
| MOD-10 | Expression/FACS descriptor | data-only mapping of FACS action units to blendshape names (no renderer, no claim of emotion detection) | — | affect.behaviour | schema validation; unknown AU rejected |
| MOD-11 | Evidence ledger hook | record every capability claim with evidence level E0–E9 and link to file/commit | CORE-08 | all | registry entry can only move off NOT_IMPLEMENTED with evidence ref |
| MOD-12 | Bounded belief-space planner | score short action sequences under a spatial stay/move belief; return a proposal only | CORE-04, CORE-08 | cognitive.functions(prediction) | known-obstacle detour, uncertainty costs, invalid transition rejection, and no execution (`world_model/stage97_planner.py`, `tests/test_stage97_planner.py`) |
| MOD-13 | Full-duplex turn controller | consume timestamped simulated audio/video events and emit speak/hold/yield plus pause/continue/stop decisions; no media generation | CORE-02, CORE-07, CORE-08, MOD-09 | senses.eye, senses.ear, affect.behaviour | deterministic event traces cover interruption, simultaneous listen/speak, cancellation, and turn recovery; report p50/p95 latency rather than claiming a universal threshold |

## 4. Plugins (optional, replaceable, permissioned)

| ID | Plugin | Interface | Notes |
|---|---|---|---|
| PLG-01 | JEPA predictor plugin | `predict(latent_state, action)` / `fit(episodes)` | sits behind CORE-04; deterministic baseline always available |
| PLG-02 | Spiking simulator plugin | `step(currents) -> spikes`, `snapshot()/restore()` | mirrors the existing toy LIF/STDP API shape |
| PLG-03 | Embodiment renderer plugin | `render(expression_vec, audio)` | out of repo scope; proprietary systems are references only |
| PLG-04 | Robotics transport plugin | transport adapter (ROS 2 / DDS / MQTT / vendor SDK) behind MOD-08 contract | licence review first; excluded from default registry |
| PLG-05 | Model provider plugin | chat/completion/embedding adapters behind CORE-02 routing | no paid calls by default; budget governed by CORE-06 |
| PLG-06 | Ontology importer plugin | import external biological ontologies with IDs/versions/licences into the crosswalk registry | follows schema in handoff §7 |

## 5. Delivery order (proposal, lowest risk first)

1. MOD-01/MOD-02 committed (finalise by pushing builder + generated registry).
2. MOD-03 memory taxonomy adapter; MOD-11 evidence ledger hook.
3. MOD-07 deterministic-baseline selector over existing JEPA evidence; MOD-05 plasticity guard.
4. MOD-04 neuromodulation signals; MOD-06 maintenance scheduler.
5. MOD-09 sensor contract with simulated sources; MOD-08 adapter contract with a fake robot adapter.
6. Cores CORE-01/02/06 ratified as interfaces only (no runtime rewrite).
7. Plugins PLG-01/PLG-02 behind existing seams; PLG-04/PLG-05 only after licence and safety review.
8. MOD-13 only after the simulated sensor event contract is stable; evaluate with consented, licensed data before any live microphone/camera integration or streaming media generation.

Every step: stdlib-first, CPU-only, no new paid services, tests runnable with `python3 -m unittest`, and an evidence note added before any entry leaves NOT_IMPLEMENTED.

## 6. JEPA and general-intelligence research status (2027-01-02)

Genesis already has a pure-standard-library Stage 91 JEPA-style grid prototype,
unseen-transition experiments, multiple predictor variants, an observable-state
selector, hidden-obstacle spatial belief, and associated evidence/tests. Stage 97
adds bounded finite-horizon planning over the Stage 96 belief interface. This is
not a V-JEPA implementation: it has no video encoder, learned temporal visual
representation, robotic dataset, or V-JEPA-scale training. No third-party model,
weights, dataset, or code were imported for Stage 97.

Stage 97 returns a short action proposal, expected-cost scores, and a most-likely
path. It does not execute actions, update memory, guarantee the path, or establish
real-world safety. Its scope is the synthetic 5x5 grid and the Stage 96 binary
stay/move belief; its unit tests are mechanism checks, not a held-out planning
benchmark. General intelligence has no single agreed threshold, and this work
does not qualify Genesis as AGI.

Research claims should retain their source and experimental boundaries. The
V-JEPA 2 paper reports pretraining on over one million hours of internet video
and a small action-conditioned robotics data phase; the V-JEPA 2.1 arXiv record
shows submission on 2026-03-15 (that is not by itself proof of a separate
product-release date). LeWorldModel reports about 15M trainable parameters and
up-to-48x planning speed in its evaluated settings. These are paper-reported
results, not Genesis targets or directly comparable benchmarks:

- [V-JEPA 2 paper](https://arxiv.org/abs/2506.09985)
- [V-JEPA 2.1 paper](https://arxiv.org/abs/2603.14482)
- [LeWorldModel paper](https://arxiv.org/abs/2603.19312)

Tavus Griffin and Nuance Labs/Nuplex are references for full-duplex,
face-to-face audio/video interaction, not general agent intelligence. Their
published latency, timing, and human-likeness results are vendor-reported,
system- and protocol-specific. Genesis has no real-time audio/video turn
controller or streaming speech/avatar renderer; MOD-13 is a simulated control
proposal only. Do not collect or transmit microphone, camera, face, or voice
data without informed consent, a clear retention policy, and a reviewed safety
boundary. See the [product comparison](./GENESIS_AGENT_COMPARISON.md#face-to-face-audiovisual-interaction-tavus-griffin-and-nuance-labs).

ElevenLabs and HeyGen/LiveAvatar are potential optional infrastructure
integrations, not required Genesis model components: speech/agent runtime,
avatar/video rendering, and hosted video-editing workspaces must remain separate
permissioned plugins. No provider SDK, key, paid call, voice, or avatar asset was
added or used for this comparison.
