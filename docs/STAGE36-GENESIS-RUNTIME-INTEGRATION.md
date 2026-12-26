# Stage 36 — Genesis canonical runtime integration

Base canonical commit: `ac7a77c01444aa3fe4cac52f514eb9ec2b2d07ed`.

## Delivered

- `genesis_model/runtime.py`: stdlib integrated runtime connecting existing Genesis modules — persistent identity, layered SQLite memory, hybrid graph memory, metacognition/reflection, NativeHiveMind/SingularMind, SmartMesh worktree lease alias, tool registry, low-bit codecs, loopback protocol bridge, organism interoception, persistent world, embodied world physics/sensors, LIF connectome, platform event bus and Ghost self-model. Provides `python -m genesis_model.runtime --demo` and `genesis-runtime` entry point.
- `genesis_model/ghost.py`: hash-chained operational self-model/audit overlay bound to identity/memory/interoception/world digests; explicitly not a consciousness claim.
- `genesis_model/embodied_world.py`: deterministic embodied physics/sensor foundation (from staged implementation), labelled simulated, no physical robotics claim.
- `genesis_model/__init__.py`: lazy optional-import layer so stdlib runtime modules import on workers without torch while preserving existing torch API.
- Tests: `tests/test_runtime_integration.py` (4 tests; 3 pass locally on iPad, torch-backed agent control-loop test skips locally and runs in CI with torch) and staged embodied world tests (6).

## Local evidence

`python3 -m genesis_model.runtime --root <dir> --demo` executed successfully on the iPad stdlib worker: identity verified, memory/graph persisted, calculator returned calculated silicon density ≈2329 kg/m3, all four low-bit codecs round-tripped losslessly, protocol loopback delivered, embodied world tick produced simulated sensors, Ghost trace verified.

## Boundary

This is functional runtime integration, not independent acceptance. Torch-backed model inference remains via the existing GenesisModelBackend/GenesisAgent; the pure-stdlib demo does not claim trained-model inference. Scientific values remain calculated/simulated with classifications preserved.
