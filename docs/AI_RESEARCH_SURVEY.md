# Genesis-focused AI research survey

## Scope and method

This is a bounded review of representative first-party technical reports,
papers, policies, and source repositories from major open-weight and hosted AI
vendors. It is not an exhaustive review of all AI research or a head-to-head
benchmark. Published capability numbers are attributed to their publishers;
they were not independently reproduced here. No benchmark or training data was
downloaded, copied into Genesis, or used to train the model as part of this
review.

## Sources reviewed

| Organization | Source | Findings relevant to Genesis |
|---|---|---|
| OpenAI | [GPT-4o System Card](https://openai.com/index/gpt-4o-system-card/) (2024) | Describes an end-to-end text, image, audio and video model and evaluates modality-specific risks such as unauthorized voice generation and speaker identification. **Lesson:** a modality claim needs an actual model path plus specific safety and capability evaluations; a dispatch interface alone is not multimodal capability. |
| Anthropic | [Responsible Scaling Policy](https://www.anthropic.com/responsible-scaling-policy), current policy page reviewed 2026-12-10 | Uses risk thresholds, evaluations, mitigations and release gates; its page also records policy revisions and risk-report updates. **Lesson:** make capability promotion conditional on evidence and explicit gates. This policy is not evidence that Genesis has the same risk or capability level. |
| Google DeepMind | [Gemini 1.5 technical report](https://arxiv.org/abs/2403.05530) (2024) | Studies multimodal long-context models and retrieval across text, video and audio; reports strong synthetic needle-in-a-haystack results. **Lesson:** test retrieval at multiple positions and modalities, but do not equate synthetic recall with general reasoning or task competence. Results are publisher-reported and use frontier-scale systems. |
| Meta | [The Llama 3 Herd of Models](https://arxiv.org/abs/2407.21783) (2024) | Describes data curation and scaling, and a comparatively straightforward dense architecture; its post-training discussion includes SFT, rejection sampling and DPO. **Lesson:** control pipeline complexity and compare changes with stable evaluations before adding complex training algorithms. |
| Microsoft | [Phi-3 Technical Report](https://arxiv.org/abs/2404.14219) (2024) | Reports a 3.8B-parameter model trained on 3.3T tokens with heavily filtered public-web and synthetic data, followed by alignment. **Lesson:** data quality and curation can make small models useful, but “small” here still means billions of parameters and trillions of tokens—not Genesis's sub-million-parameter experiment. |
| Mistral | [Mixtral of Experts](https://arxiv.org/abs/2401.04088) (2024) | Describes sparse MoE routing and an instruction-tuned variant using SFT and preference optimization. **Lesson:** MoE trades active computation for routing, memory and serving complexity; it is not a shortcut for the current tiny dense checkpoint. |
| Alibaba / Qwen | [Qwen2.5 Technical Report](https://arxiv.org/abs/2412.15115) (2024–2025) | Reports an 18T-token pretraining corpus, over one million SFT samples and multistage preference/RL post-training, with base, instruct and specialized families. **Lesson:** capability is built as a staged data-and-evaluation pipeline, not by adding architecture labels to one model. |
| NVIDIA | [Nemotron-4 340B Technical Report](https://arxiv.org/abs/2406.11704) (2024) | Describes base, instruction and reward models plus a synthetic-data alignment pipeline. The report says over 98% of its alignment data was synthetic. **Lesson:** synthetic data can scale alignment only with quality filters, preference ranking and independent evaluation; model-generated targets are not automatically reliable. |
| DeepSeek | [DeepSeek-V3 repository](https://github.com/deepseek-ai/DeepSeek-V3) and [technical report](https://arxiv.org/abs/2412.19437) (2024) | The repository describes 671B total / 37B active parameters, MLA, DeepSeekMoE, auxiliary-loss-free balancing, multi-token prediction, and a 14.8T-token pretrain plus SFT/RL. Its inference code is CUDA/NCCL- and FP8-oriented; code and model licensing are separate. **Lesson:** use its staged, measured training and efficiency research as references, not its frontier-scale architecture or hardware assumptions as a direct patch to an 850K-parameter portable model. |
| xAI | [Grok-1 repository](https://github.com/xai-org/grok-1) (2024) | The public repository presents JAX example code to load and run a 314B-parameter checkpoint; it is not a general training-data or end-to-end training recipe. **Lesson:** distinguish inference release artifacts from reproducible training pipelines. |
| Anthropic (model release overview) | [Claude 3 family announcement](https://www.anthropic.com/news/claude-3-family) (2024) | Presents vendor-reported capability, latency, vision, refusal and factuality comparisons. **Lesson:** report benchmark conditions and vendor attribution; these comparisons are not Genesis measurements. |

This selection intentionally spans proprietary hosted systems, open-weight
models, source repositories, technical reports and safety governance. “Open
weights,” “open code,” “open data” and “reproducible training” are distinct
properties. Check each model/data license independently before reuse.

## Synthesis for Genesis

1. **Fix data correctness before scaling.** Genesis's old SFT code serialized a
   167-token tool trace, then retained only the last 128 tokens; the first
   `<|tool_call|>` was at token 34 and was removed when tail truncation began at
   token 39. The implementation now creates one sample per assistant turn and
   has a regression test that preserves an early tool call across a long tool
   result.
2. **Measure the change rather than claim success.** A comparable 1,000-step,
   512,000-token run of the 850,304-parameter checkpoint produced valid,
   correctly named calls in 2 of 4 elementary cases (50%). The calculator and
   directory-list cases still emitted malformed calls. This tiny smoke set is
   not a reliable general tool-use score; it shows improvement over the prior
   0/4 run, not production readiness.
3. **Build a licensed, versioned data pipeline.** Track source/license,
   collection date, deduplication, quality filters, training/evaluation splits,
   hashes and transformations. Keep gated benchmark questions, including HLE,
   local and evaluation-only under their conditions.
4. **Separate stages and objectives.** Establish a stable pretraining baseline,
   then instruction/tool SFT, then preference optimization only when a
   reviewed preference dataset, reward checks and held-out evaluations exist.
   Avoid adding RL, MTP, MoE or specialized attention until an ablation shows a
   measurable gain at Genesis's actual scale.
5. **Evaluate task completion, not just output shape.** Expand tool tests to
   multiple tools per prompt, valid argument schemas, policy decisions,
   execution outcomes, recovery from errors and held-out paraphrases. Report
   confidence intervals when the sample count supports them.
6. **Keep interface and capability claims separate.** A modality registry,
   body visualization, virtual quantum circuit or Nostr adapter does not by
   itself mean the model understands images, emulates a brain, runs on quantum
   hardware or verifies external content.
7. **Preserve provenance and safety boundaries.** The new decentralized
   adapters are opt-in, read-only, endpoint-configured and network-gated.
   Their relay/gateway content is marked untrusted and cryptographic integrity
   is not claimed. The anatomy viewer is a schematic, not medical simulation
   or whole-brain emulation; emotion cues are manually selected examples, not
   emotion recognition.

## Priority order

1. Maintain the SFT alignment/truncation regressions and improve the four-case
   result using held-out, multi-tool examples.
2. Establish small, licensed, domain-specific training and validation sets with
   provenance and overlap checks.
3. Add task-level agent evaluations and independent review before making
   capability claims.
4. Only then prototype architecture ideas (for example MTP) behind ablations
   and checkpoint-format compatibility tests.
5. Treat open-source and vendor systems as research references; do not copy
   code or weights without license review or equate their published scores
   with Genesis results.
