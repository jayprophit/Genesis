# Genesis compact JEPA-style world-model prototype (Stage 91)

Canonical owner: **Genesis**. This is an original pure-Python standard-library experimental
prototype inspired by the JEPA research family; it does not copy research code or weights,
and it is not I-JEPA/V-JEPA/LeJEPA or equivalent to foundation-scale models.

## Research references (not yet independently reproduced)

- I-JEPA: https://arxiv.org/abs/2301.08243
- V-JEPA 2: https://arxiv.org/abs/2506.09985
- LeJEPA: https://arxiv.org/abs/2511.08544

## Scope

- Action-conditioned deterministic 5x5 grid transitions (synthetic, reproducible seed).
- Context encoder, EMA target encoder (stop-gradient), latent predictor, latent MSE objective.
- Collapse detection using covariance eigenvalue effective rank and latent standard deviation.
- Baselines: persistence and linear observation predictor mapped through target encoder.
- Multi-step rollout MSE, checkpoint persistence (0600), experiment evidence JSON.
- CPU float64; no torch/numpy/GPU dependency; zero additional spend.

## Current status

Experiment `GENESIS-JEPA-PROTO-2026-4` is **BENCHMARKED** (single-seed local experiment,
not independently verified, not integrated with Ergynth/Hive Mind). See
`docs/evidence/stage91-jepa-prototype.json` and `experiments/checkpoints/`.

## Limitations

Tiny synthetic domain only; no multimodal/binary/ternary/quantisation experiments; no decoder
or pixel/token equivalence; variance/covariance regularisation beyond EMA and conservative
collapse rejection not yet benchmarked; single-seed evidence requires independent reproduction.
