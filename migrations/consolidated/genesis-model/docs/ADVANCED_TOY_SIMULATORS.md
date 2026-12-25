# Advanced Toy Simulators (SIMULATED ONLY)

**Module:** `genesis_model/advanced_sim.py` · **Tests:** `tests/test_advanced_sim.py` — 8 passed locally.

Four deterministic, stdlib-only toy simulators for the Genesis research substrate:

| Simulator | Toy mechanism | Explicit scope |
|---|---|---|
| `LIFConnectome` | Leaky integrate-and-fire network with weights, threshold, refractory, spike history and snapshot/restore | WBE-style spiking toy, **not** a biological brain or real WBE |
| `NeuromorphicSTDP` | Event-driven neurons + exponential STDP window, bounded weights | Toy plasticity; no neuromorphic chip/hardware |
| `SuperfluidLightField` | 1D complex Gross–Pitaevskii-inspired split step, normalised state, observable spread/mean | Classical simulation only; no physical superfluid/light hardware |
| `VirtualNanoSwarm` | Chemotaxis-like sensing, separation and bounded movement with deterministic RNG | Virtual agents only; no real nanotech/robots |

All classes support validation, deterministic snapshots/restore where applicable and explicit finite bounds; no external dependencies, GPUs, sensors or network calls. These are research toys for algorithm/interface tests, not medical, hardware or production claims.
