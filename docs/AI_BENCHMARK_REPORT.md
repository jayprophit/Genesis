# Genesis AI capability and benchmark report

**Evidence snapshot:** 2027-01-02. Public leaderboards are dynamic; cited
results are reported by their publishers and were not reproduced by Genesis.

## Executive result

Genesis is an early local research model and agent runtime, not a
mass-adoption-equivalent assistant. The latest measured experiment used an
850,304-parameter checkpoint trained for 1,000 steps on 512,000 tokens. On the
same four elementary, single-tool smoke cases, it emitted valid, correctly
named tool calls in **2 of 4** cases (50%); the calculator and directory-list
outputs were malformed. A 32-token CPU decode measured **494.14 tokens/s** in
this run. Both measurements are single-run local evidence, not product
benchmarks or comparisons with hosted models.

The checkpoint and its generated outputs are temporary local artifacts, not
shipped model weights. SFT now shifts targets for next-token prediction and
builds separate samples for each assistant turn. The prior tail-truncation bug
was confirmed on a 167-token trace: at block size 128, the first tool-call
marker at token 34 was removed when truncation retained tokens from index 39.
Regression tests cover both target alignment and preserving an early tool call.
The corrected data pipeline improved this tiny smoke score but did not make
tool use reliable.

No HLE score is available: the HLE dataset is not present locally, and its
official dataset page requires accepting access conditions and says not to
share or redistribute the benchmark. The local model must not be described as
HLE-tested or five-star.

## Current capability inventory

| Area | Implemented evidence | Honest status |
|---|---|---|
| Narrow language model | First-party decoder-only checkpoint and local inference | Experimental; no uncontaminated general-knowledge score |
| Agent/tool use | Proposal/policy/execution loop, workspace-scoped tools, approval-gated writes, audit metadata | Safety controls have tests; latest 4-case smoke score is 2/4, with malformed calls remaining |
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
| Elementary tool formatting and expected tool name | 2/4 correct in the latest checkpoint's four-case smoke set; two outputs were malformed |
| HLE reasoning | Not measured; authorized dataset absent |
| Held-out text quality | Not measured on a locally available uncontaminated corpus |
| Real-image/video understanding | Not measured on licensed real-world data |
| Audio/video generation | Not available |
| Local decode speed | 494.14 tokens/s, one 32-token CPU measurement; not a cross-model ranking |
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
4. **Improve task capability before scaling stars.** Continue from the SFT
   alignment and turn-preservation fixes; improve formatting and selection on
   held-out multi-tool prompts, then measure execution success, factuality,
   refusal boundaries, latency, and resource use.
5. **Add modalities only with real backends and consented data.** Keep
   generated identities clearly labeled as AI, use licensed/consented
   likenesses and voices, and do not optimize for deceiving people.
6. **Compare fairly.** Run the same allowed prompt/task protocol on exact
   model versions and report external API results separately from local
   measurements. No paid API or external model was invoked for this report.
