# Chinese Robotics Platforms — structured AI handoff (derived)

> **Provenance note:** derived 2026-12-28 from the absorbed ChatGPT conversation "Chinese Robotics Platforms" (https://chatgpt.com/c/6b321fad-46cc-83ed-903c-df4c6f937039). Transcript capture, turn index and the honest capture extent are in `docs/GENESIS_CHINESE_ROBOTICS_PLATFORMS_CONVERSATION_2026-12-28.md`. Everything here is **proposal / research input**; nothing in the conversation is implementation or verification evidence, and the numbers quoted inside it are the assistant's unverified restatements of public sources.

## 1. Executive summary

Starting from a market note on Chinese humanoid robotics (Unitree, AgiBot, UBTECH, XPeng, Fourier, X-Humanoid, Leju, Droidup), the conversation developed a long architecture dialogue about Genesis:

1. A universal robotics architecture across vendors with a free/open-source stack (ROS 2, MuJoCo, Gazebo, Isaac Lab, LeRobot, OpenVLA, MoveIt 2, Nav2, micro-ROS, ...).
2. Biomimicry and V-JEPA-style predictive world models as complementary to imitation learning.
3. An expanded "Genesis" architecture: WBE, neuromorphic computing, hybrid AI (—LLM/JEPA/VLA/LCM/LAM”), memory systems, artificial physiology, Hive Mind, universal compute substrate (binary/ternary/quantum/neuromorphic...).
4. Photorealistic interaction (Nuance Labs Emma/Nuplex, Tavus Griffin, MetaHuman, FACS) and an affective/behavioural/social intelligence layer.
5. A **Human Brain -> AI Master Crosswalk** and a **Complete Human Body -> AI Crosswalk**, each ending in a proposed permanent registry schema, fidelity levels and implementation order.
6. Two gap analyses (technologies/mechanisms; extraordinary abilities and perceptions) with an E0–E9 evidence classification.

## 2. Confirmed owner objectives (stated in the conversation)

- Apply the research to Genesis, Aetherius OS, Aetherius ONE and Ergynth; build a universal (vendor-neutral) robotics architecture rather than tying Genesis to one manufacturer.
- Virtual-hardware-first: develop and train in simulation before buying hardware.
- Preserve independent Hive Minds per primary platform with optional federated collaboration.
- Keep the original Genesis vision (WBE, neuromorphic, virtual nanomachines, binary/ternary/quantum, Hive Mind) as the foundation; new technologies become implementation mechanisms, not a redesign.
- Zero additional expenditure and existing permanent requirement IDs preserved (repeatedly stated in the assistant's closings).

## 3. Architecture / requirement candidates extracted (all PROPOSED)

| Candidate area | Content in the conversation | Closest existing Genesis surface | Disposition |
|---|---|---|---|
| Robotics interoperability | universal robot description, capability/safety contracts, ROS 2 / DDS / CAN / MQTT, vendor SDK adapters, sim-to-real pipeline | `genesis_model/embodied_world.py`, `genesis_model/platform_services.py`, `genesis_model/aetherius_bridge.py`, fork `genesis-world` | SPEC — new, no runtime robot support in repo |
| Predictive world models | JEPA / V-JEPA family, forward/inverse models, latent prediction benchmarks vs deterministic baselines | `world_model/`, `scripts/run_jepa*.py`, `docs/evidence/stage9*.json`, `tests/test_jepa*.py` | PARTIAL — prototypes and evidence exist; conversation's V-JEPA figures are **not** reproduced or verified here |
| Neuromorphic / spiking | LIF, STDP, stdp plasticity, glia-inspired maintenance, virtual neuromorphic processor, NIR interoperability | `genesis_model/advanced_sim.py` (LIFConnectome, NeuromorphicSTDP) + `tests/test_advanced_sim.py` | PARTIAL — toy simulators only; no processor or WBE |
| Memory taxonomy | episodic/semantic/procedural/prospective/working/sensory/spatial/autobiographical/associative, consolidation, reconsolidation, forgetting, provenance | `genesis_model/memory_layers.py`, `genesis_model/hybrid_memory.py`, `genesis_model/hive_knowledge.py` | PARTIAL — several memory layers exist; taxonomy coverage not audited here |
| Brain/body crosswalk registry | permanent registry schema, fidelity L0–L10/L0–L12, evidence E0–E9, mapping classes | **new** — `genesis_model/crosswalk.py`, `scripts/build_crosswalk_registry.py`, `tests/test_crosswalk.py` | IMPLEMENTED LOCALLY (parser/validator/coverage + builder); registry data is a first tranche of 341 curated entries, proposal-only |
| Affective/behavioural layer | FACS AUs + facial muscles, eye/gaze, prosody, body language, emotion frameworks, datasets (AffectNet, RAVDESS, IEMOCAP ...) | — (`genesis_model/organism_sim.py`, `metacognition.py`` are unrelated) | SPEC — not implemented; dataset licensing unresolved |
| Photorealistic embodiment | Nuplex/Griffin-inspired full-duplex audiovisual interaction, MetaHuman/FLAME/SMPL-X, imagination engine | — | SPEC — no renderer/avatar in repo; proprietary systems are references only |
| Artificial physiology / Nanobody runtime | organ-system analogues, homeostasis, immune/security mapping, repair | `genesis_model/organism_sim.py` (toy), `docs/evidence/stage96-memory-benchmark.json` | SPEC / research |
| Scientific discovery engines | theorem proving, symbolic regression, causal discovery, PINNs, automated experiment design | `genesis_model/tools.py` (calculator/files/time/search) | SPEC |
| Self-modification guardrails | sandboxed, versioned, independently tested, reversible changes; cannot disable safety/acceptance | `genesis_model/agent_approval.py`, `tests/test_agent_approval.py` | PARTIAL (approval gate exists for tool calls) |

## 4. Numbers quoted in the conversation (NOT verified here)

-
Chinese humanoid production 2026: >40,000 units H1, tracking toward 100,000+ full year (assistant restatement of linked press reports).
- V-JEPA 2: 1M+ hours video pretraining, 62 hours robot data; action anticipation 39.7% vs 27.6% (PlausiVL); motion understanding 77.3% vs 69.7%; MVP VQA 44.5% vs 39.9%; 16 s/planned action vs 240 s for Cosmos on an RTX 4090; 300M/600M/1B encoder variants.
- Genesis JEPA experiments quoted back by the assistant: deterministic movement baseline 100% (simple) / 86.93% (hidden obstacles); JEPA V1 50.27%; JEPA V2 38.00%. These match the shape of `docs/evidence/stage95-*.json` and `stage96-*.json`; check those files for the authoritative, repo-owned numbers before citing.
- Biological scale reference values: ~86 billion neurons, 100T+ synapses, ~20 W, 6 cortical layers, 12 cranial nerve pairs, 31 spinal nerve pairs, 206 bones, 600+ skeletal muscles, 30–40 trillion cells, ~20,000 protein-coding genes, ~3.1 Gb haploid genome, 46 chromosomes.

## 5. Decisions taken while absorbing (this change)

1. Treat the whole conversation as **proposal-only**; no claim of implementation or verification of any capability it describes.
2. Do not import any third-party code, weights, datasets or licences mentioned (ROS 2, MuJoCo, snnTorch, Loihi, Nuplex, Griffin, AffectNet, ...): the handoff only records them as research candidates subject to licence review.
3. Capture what could be applied safely now: the **crosswalk registry concept** (permanent IDs, layers, mapping classes, fidelity targets, evidence levels, honest coverage counters) as a stdlib module + builder + tests.
4. Keep the registry data as a *builder-generated* artifact (source of truth = `scripts/build_crosswalk_registry.py`) so it stays reviewable in diffs; the generated JSON is untracked by default until a maintainer decides to commit it (`registry/NEUROCOGNITIVE_CROSSWALK.json`, 341 entries, 24 layers).
5. Do not touch existing modules; `tests/conftest.py` imports torch, so the new test is runnable with plain `python3 -m unittest tests.test_crosswalk` on a stdlib-only worker.

## 6. Implemented in this change (evidence: local run, not independent acceptance)

- `genesis_model/crosswalk.py` — `Crosswalk` registry loader with strict schema validation (required fields, unique `bio_id`, known `mapping_class` / `evidence_level` / `fidelity_target`), lookup (`get`, `by_layer`, `find`, `by_counterpart`, `by_technology`), `coverage()` (counts by layer/class/status, `implemented_fraction` stays 0.0 until evidence is recorded, `mapped_fraction` explicitly documented as "entries recorded here, not coverage of human biology"), `unmapped()`, and a CLI (`stats`, `find`, `layer`, `validate`).
- `scripts/build_crosswalk_registry.py` — deterministic builder for `registry/NEUROCOGNITIVE_CROSSWALK.json`; 341 entries across 24 layers (cortex 17, Brodmann 25, connectivity 11, subcortical 19, cerebellum 14, brainstem 12, cranial nerves 12, spinal/PNS 13, neuron 18, neural models 12, plasticity 14, glia 7, neurochemistry 19, oscillations 5, networks 11, cognition 26, memory 21, human senses 10, affect/behaviour 17, sleep/consciousness 13, body hierarchy 15, organ systems 11, eye 11, ear 8) plus the E0–E9 evidence scale, nine mapping classes and brain (L–L10) / body (L0–L12) fidelity scales.
- `tests/test_crosswalk.py` — 5 stdlib `unittest` tests (load/fields, lookup/search/layers, honest coverage, malformed-registry rejection, CLI); all 5 pass locally with `python3 -m unittest tests.test_crosswalk` (Python 3.14, stdlib only, 2026-12-28).
- This handoff and the conversation catalogue.

Status of these items: **PROPOSED/IMPLEMENTED locally, TESTED locally, NOT independently verified.**

## 7. Gaps and follow-ups (ordered)

1. Commit the full verbatim transcript (245,219 chars) to Aetherius-OS as the canonical absorbed copy and add the AC-27 entry to `docs/ABSORBED_CHATS_REGISTRY.json` (+ `.md`) with topics, related entries and scope notes; add a pointer doc in Genesis per estate convention.
2. Commit the generated `registry/NEUROCOGNITIVE_CROSSWALK.json` (or generate it in CI with `python3 scripts/build_crosswalk_registry.py` and diff-check it).
3. Extend the registry beyond the curated first tranche to the remaining tables of the conversation (body organs/cell types/genes) and then to external ontologies (Uberon, Cell Ontology, FMA, Ensembl, UniProt ...) with original IDs, release versions and licence fields — the conversation itself lists ~29 reference databases; none imported yet.
4. Reconcile crosswalk `genesis_counterpart` names with real Genesis modules/symbols (`genesis_model/*`), replacing aspirational names ("Executive Intelligence Engine", "Nanobrain Runtime", ...) with either an existing symbol or an explicit `No equivalent required` / `Unmapped` class.
5. Verify or drop the quoted benchmark numbers (V-JEPA 2 and Genesis JEPA stage 95/96) against primary sources; keep repo evidence as the only citable numbers.
6. Licence review before any of the named stacks (ROS 2, MuJoCo, Isaac Lab, LeRobot, OpenVLA, snnTorch, Nuplex/Griffin, affect datasets) is adopted.
7. No hardware, no new dependencies, no paid services were used: consistent with the conversation's virtual-hardware-first and £0-expenditure constraints.

## 8. Not established (explicit)

- No robotics runtime, WBE, neuromorphic processor, affective engine, photorealistic interaction engine, imagination engine, scientific-discovery engine or Nanobody runtime exists in this repository because of this conversation.
- The conversation's claim that Genesis "already included" many of these capabilities is the assistant's recollection of earlier chats; it was not verified against this repository.
- No completion percentage is claimed.
