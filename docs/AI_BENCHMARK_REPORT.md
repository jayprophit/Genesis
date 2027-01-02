# Genesis AI capability and benchmark report

**Evidence snapshot:** 2027-01-02. Public leaderboards are dynamic; cited
results are reported by their publishers and were not reproduced by Genesis.

## Executive result

Genesis is an early local research model and agent runtime, not a
mass-adoption-equivalent assistant. The current 768,256-parameter checkpoint
was trained for 200 steps on 102,400 tokens. Its included smoke evaluation
produced valid tool calls in **0 of 4** elementary cases (0% format validity,
0% correct tool selection). A 32-token CPU decode measured **641.43 tokens/s**
in this single run; that throughput is not directly comparable with hosted
products or other hardware.
This checkpoint predates the later SFT-tokenizer/provenance correction, so it
does not validate that newer training path.

No HLE score is available: the HLE dataset is not present locally, and its
official dataset page requires accepting access conditions and says not to
share or redistribute the benchmark. The local model must not be described as
HLE-tested or five-star.

## Current capability inventory

| Area | Implemented evidence | Honest status |
|---|---|---|
| Narrow language model | First-party decoder-only checkpoint and local inference | Experimental; no uncontaminated general-knowledge score |
| Agent/tool use | Proposal/policy/execution loop, workspace-scoped tools, approval-gated writes, audit metadata | Safety controls have tests; checkpoint tool selection is 0/4 |
| Generative text | Local text backend adapter and modality dispatch contract | Text dispatch exists; generation quality is not qualified |
| Image understanding | Synthetic-shape training path and vision components | Not real-world image or video understanding |
| Image/audio/music/video/3D generation | Extensible modality contracts | No generation backend or model weights installed |
| AI teams | Bounded analysis-only concurrent backend calls | Software orchestration; not autonomous coding workers |
| Quantum AI | Classical state-vector toy simulator | Not a QPU, quantum-trained model, or quantum acceleration |
| Ternary / neuromorphic / nano-inspired | Balanced-ternary ALU, LIF/STDP and abstract swarm simulations | Classical research simulations, not physical hardware |
| Safety, identity, privacy | Local approval policies and in-memory tamper-evident metadata | Not production IAM, durable audit, compliance, or independent certification |

These are separate capability families, not a single “all AI” switch. Symbolic
reasoning, supervised/self-supervised learning, reinforcement learning,
planning, retrieval, generative models, multimodal perception, agents,
neuromorphic networks, and quantum computing require different data,
algorithms, and evaluation. Genesis should add them behind explicit,
measurable interfaces rather than mark a concept as implemented because a
simulation or document exists.

## External comparison and benchmark choice

Do not compare unlike measurements or combine vendor claims into one score.
Use task-matched public suites and record exact model/version, prompting,
hardware, tools, data split, and date:

| Capability | Suitable reference | What it measures / caveat |
|---|---|---|
| Broad knowledge/reasoning | [Humanity's Last Exam (HLE)](https://lastexam.ai/) | 2,500 expert-authored multimodal questions; gated dataset and contamination-sensitive. Requires authorized local data and an appropriate grader. |
| Multimodal academic reasoning | [MMMU](https://mmmu-benchmark.github.io/) | Images and expert questions spanning subjects; not a measure of interactive video or generation quality. |
| Software engineering | [SWE-bench](https://www.swebench.com/) | Repository issue resolution, including a 500-item Verified split; results depend heavily on agent harness, environment, and retries. |
| Broad model trade-offs | [Artificial Analysis](https://artificialanalysis.ai/leaderboards/models) | Publishes model intelligence, price, latency, speed, and context comparisons; dynamic and provider/hardware dependent. |
| Holistic evaluation | [Stanford HELM](https://crfm.stanford.edu/helm/) | Multi-metric, broad-coverage evaluation; no one benchmark is complete. |
| Face-to-face interaction | [NVIDIA Video-MME](https://video-mme.github.io/) and purpose-built duplex tests | Video understanding and interaction need separate perception, turn-taking, latency, and generation measures. A still-image score is not a duplex score. |

The official [HLE model results](https://huggingface.co/datasets/cais/hle)
page currently displays leading submissions around 70% on its reported score.
That is context, not a Genesis comparison: Genesis has not run HLE, and its
four-case tool-format test is a different task. Avoid test-set reuse in
training, prompt tuning, or development.

## Provisional evidence scorecard

This is a gap report, not a consumer star rating. An unrated capability is not
silently treated as zero or five.

| Dimension | Evidence-based status |
|---|---|
| Elementary tool selection | 0/4 correct in the current checkpoint's smoke set |
| HLE reasoning | Not measured; authorized dataset absent |
| Held-out text quality | Not measured on a locally available uncontaminated corpus |
| Real-image/video understanding | Not measured on licensed real-world data |
| Audio/video generation | Not available |
| Local decode speed | 641.43 tokens/s, one 32-token CPU measurement; not a cross-model ranking |
| Safety controls | Unit-tested local controls; production and independent review remain open |

Five stars should require a declared rubric, a held-out evaluation set,
repeatable commands, sufficient sample counts, uncertainty reporting, and
independent review. Unit-test pass rates and simulator output are not model
quality stars.

## Fastest credible path

1. **Secure evaluation inputs.** Obtain permission to use HLE under its
   published conditions and place an authorized copy in a local-only
   evaluation directory. Do not upload, mirror, commit, or train on it.
2. **Build a reproducible evaluator.** Preserve official examples and modality
   metadata, separate text-only and image questions, use the benchmark's
   accepted grading method, record failures and abstentions, and hash the
   dataset manifest without publishing question content.
3. **Establish non-HLE held-out sets.** Use licensed text, image, audio, and
   video data with source hashes and a strict training/evaluation split.
4. **Improve task capability before scaling stars.** Fix tool-call formatting
   and selection first; then measure task completion, factuality, refusal
   boundaries, latency, and resource use.
5. **Add modalities only with real backends and consented data.** Keep
   generated identities clearly labeled as AI, use licensed/consented
   likenesses and voices, and do not optimize for deceiving people.
6. **Compare fairly.** Run the same allowed prompt/task protocol on exact
   model versions and report external API results separately from local
   measurements. No paid API or external model was invoked for this report.
