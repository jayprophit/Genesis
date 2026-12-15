# Proposed Phase 4 — minimal offline scripted native-agent verification

**PROPOSED ONLY. Not implemented or executed during Phase 3H.**
Use a new GitHub-backed development branch, for example
`development/phase4-scripted-agent`, created from the explicitly owner-selected
baseline (after security PR review/merge, or from its exact reviewed commit with
ancestry documented). Do not append Phase 4 changes to the security PR or duplicate
GenesisAgent, ToolRegistry, ScriptedBackend or model behavior.

## Existing implementation and import blocker

Reviewed at `dcd26a628c4685a79e61576de8cfa25e3a59d806`:

- `genesis_model/agent.py:79-93`: existing ScriptedBackend records prompt snapshots
  and returns supplied responses; no model inference is required for it.
- `agent.py:125-184`: real GenesisAgent owns message construction, parses proposals,
  invokes the real registry, appends a JSON tool observation, records events and
  terminates on an answer or max_steps.
- `tests/test_agent.py`: three existing tests already cover the calculator happy
  path, a max-step loop and error observation; Phase 3G CPU jobs actually ran these
  with real PyTorch. Phase 4 strengthens offline boundary/trace assertions, not a
  new agent implementation or first-ever claim of that existing test.
- Import blocker 1: `genesis_model/__init__.py` eagerly imports .model, .checkpoint,
  .agent and .train for public exports. Importing a package submodule executes it.
- Import blocker 2: `agent.py:19-22` eagerly imports torch and GenesisModel even
  though those names are used only in postponed type annotations. Backend generation
  calls methods on a caller-supplied real model; it need not import a fake model.
- The iPad currently has no torch. Therefore simply importing real
  `genesis_model.agent` is not a legitimate dependency-free entry point yet. Avoid
  tests/conftest.py for a standard-library smoke test; it also imports model code.

## Smallest proposed import-only separation

1. Keep lightweight package exports available. Make heavyweight public exports
   lazy through an explicit module-to-name map and module `__getattr__` (PEP 562),
   caching the real exported object on access. Preserve `__all__`, class identity,
   import paths and real import failures when model/training functionality is
   requested. Add `__dir__` only if needed to preserve discovery. Do not catch
   ImportError and silently provide substitutes. `from genesis_model import *`
   may still require optional heavyweight dependencies, as it did before.
2. In agent.py, move annotation-only torch/GenesisModel imports behind
   TYPE_CHECKING, retaining postponed annotations and the same classes/method bodies.
   Keep lightweight tokenizer constants/imports and native tools real. The actual
   tokenizer/config top-level imports were inspected in 3H and are standard-library
   only; checkpoint/train/model pull in torch. Recheck that graph on the new baseline.
   Document/test any runtime `typing.get_type_hints`/annotation-introspection
   compatibility consequence rather than claiming TYPE_CHECKING is invisible to
   every reflection user. If real annotation evaluation requires names, design an
   explicitly reviewed lazy resolution path; never fabricate torch.Tensor.
3. Do not move/replace GenesisAgent control flow, add model stubs, patch sys.modules
   with fake torch, bypass the initializer using a counterfeit package, copy the
   agent classes, or suppress the expected failure for unavailable model features.
   These would not establish ordinary dependency-free native imports.

No package/agent code was changed in 3H. This proposal needs approval before edits.

## Minimal real offline test after approved import-only changes

Use ordinary imports of real GenesisAgent, existing ScriptedBackend and real
hardened default_registry, plus a TemporaryDirectory as workspace. Keep network
false, no approver, no model, no checkpoint and no optimizer. Guard urllib/socket
paths and verify zero attempts. Use always-active checks if also running under -O.

Scripted responses, in order:

1. `<|tool_call|>{"name":"calculator","arguments":{"expression":"17 * 24"}}<|/tool_call|>`
2. `17 * 24 is 408.`

Run the real agent with max_steps=2 and task `What is 17 * 24?`.
Assert all of the following:

- answer is exactly the final scripted text, steps=2, stopped_reason=`answer`;
- exactly one call, name=calculator, arguments exactly the expression above;
- exactly one actual ToolResult, ok=true, output exactly `{"value":408}`;
- exactly two backend prompt snapshots (no extra backend iteration);
- first snapshot roles `[system,user]`, with the expected task/system prompt;
- second snapshot roles `[system,user,assistant,tool]`, assistant content exactly
  the first scripted proposal and tool JSON equal to the actual result.to_dict();
- the second generation was given the real 408 observation before the final
  scripted answer. This proves control-flow/observation plumbing, **not** learned
  reasoning or semantic dependence in a pretrained model;
- event kinds exactly `[start,model,tool,model,answer]`, model step details 1 then 2,
  and the tool event contains the same proposal/result; no stop event on success;
- tool schemas supplied by the real registry, no unauthorized write/network action,
  no extra result/call after answer, and no source/fixture escape.

Check event order by list position, not strict wall-clock monotonicity (timestamps
use time.time and clocks may adjust). No arbitrary model package import, training,
remote service or fake dependency is needed for this test.

Minimal stopping companion: same first proposal with max_steps=1 must execute the
calculator once, produce 408, then stop with reason max_steps, steps=1 and event
kinds `[start,model,tool,stop]`; it must not consume a second scripted answer.
Preserve the existing three package tests and their real-dependency path.

## Verification and backup gates for the separate branch

- Record chosen parent, review candidate diff and hash all changed files. Only the
  import boundary and a small standalone smoke test should change; no tool-source
  pin update or registry/agent algorithm changes are needed.
- Run the offline smoke normal/-O on iPad with no torch installed. Verify ordinary
  imports do not load torch/model/train/checkpoint unless their exports are used.
- Verify a genuine request for model/training functionality fails clearly without
  dependencies, rather than appearing to work through a substitute.
- On actual Linux/Windows/macOS CPU environments with real dependencies, preserve
  public exports, GenesisModelBackend inference path and the existing 24 tests;
  add import/export/reflection compatibility checks before claiming preservation.
- Re-run all pinned 186 standalone security checks in both modes; tools.py and its
  checkpoint should remain byte-identical. Confirm no neural training executed.
- Commit tested import-only candidate and evidence with descriptive messages,
  push non-force, verify remote hashes/ancestry, and open a separate draft PR if
  authorized. Do not claim hosted results until actual jobs complete.

**Next authorization requested:** approve this bounded Phase 4 import-only plan
and new branch after deciding the Phase 3H review. No Phase 4 development begins
implicitly from drafting this document.
