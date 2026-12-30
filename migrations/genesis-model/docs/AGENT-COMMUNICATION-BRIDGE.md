# Agent Communication Bridge — Genesis / Hive Mind module

**Status:** design + routing map · **Date:** 2026-12-23
**Shared owners:** `Genesis-Model`, `Aetherius-OS` and `Aetherius_One`
**Absorbed repo:** [`jayprophit/hive-mind`](https://github.com/jayprophit/hive-mind) (formerly `hive-mind-rea-template`) → merged into Genesis as the communication bridge, then shared/integrated into Aetherius-OS and Aetherius One; old repo becomes deletable after all three integrations are verified.

## Purpose

Let AI agents on the Aetherius estate talk to each other across **5+ agent communication languages and protocols**, with one internal message contract, one identity/authorisation authority (`Agent-Bridge`), one audit trail, and one knowledge layer (Genesis / hive-mind Obsidian vault + SQLite knowledge store).

**Critical honesty note on Gobble:** a public standard named “Gobble” for AI agent communication was **not located** in the repository corpus or public search. Treat Gobble as an **owner-defined/experimental language** until the owner supplies its grammar/spec. Do not invent or claim a standard. The bridge exposes a `GobbleCodec` adapter slot marked `SPEC_REQUIRED`; until then it can only carry raw/structured payloads with an explicit `language=gobble-unspecified` label.

## Target architecture

```
 agents / Pi-Agent(Aetherius One) / IDE / Apps
                 │
      Aetherius internal message envelope (ATSM v1)
                 │
   ┌─────────────┴─────────────┐
   │ Genesis communication     │  ← absorbed hive-mind
   │ bridge (routing, codecs,  │
   │ translation, memory)      │
   └─────────────┬─────────────┘
                 │  identity, policy, approvals, audit
             Agent-Bridge
                 │
 transports: in-process · loopback · HTTP/WebSocket/gRPC · NATS · libp2p/Nostr · Tor/onion (opt-in)
```

Genesis owns the communication-bridge core, routing, translation and knowledge memory; **Aetherius-OS** embeds the runtime/host bridge, **Aetherius One** embeds the agent-level bridge, and **Agent-Bridge remains the sole authority** for permissions, approvals, tool execution and audit. The bridge never grants itself capabilities or executes privileged tools.

## Supported languages/protocols (adapter matrix)

| # | Language / protocol | Kind | Adapter status | Notes |
|---|---|---|---|---|
| 1 | **Gobble** | Owner-defined compact agent language | `SPEC_REQUIRED` | No public spec found in repo/web search; owner must supply grammar/examples. Adapter skeleton only; never claim conformance. |
| 2 | **Aetherius Typed Semantic Message (ATSM v1)** | Canonical internal envelope (JSON/MessagePack) | `SPEC_DEFINED_HERE` | Sender/receiver, task/team/parent IDs, performative, hypotheses, evidence refs, capabilities, approvals, status, timestamps/logical clock, trace, schema version. |
| 3 | **MCP** | Tool/resource protocol | Adapter target | Tools/resources via MCP client/server; policy and approvals stay in Agent-Bridge. |
| 4 | **A2A (Agent2Agent)** | Agent interoperability protocol | Adapter target | Agent cards, task delegation/status, external agents; map to ATSM task IDs. |
| 5 | **FIPA-ACL / KQML** | Classical agent communication languages | Codec target | Speech acts/performatives: inform, request, propose, accept/refuse, failure, cfp, subscribe; map to ATSM intent/performative. |
| 6 | **AgentSpeak / Jason ACL** | BDI agent messaging | Codec target | Belief/desire/intention messages mapped to ATSM plus Genesis memory references. |
| 7 | **ACP / AG-UI / external agent APIs** | Agent/UI interop protocols | Adapter slot | Verify exact versions/terms before implementing; never assume compatibility. |
| 8 | **Human-readable natural language** | Fallback | Always available | Labelled as natural language, not structured protocol; untrusted text is data, never instructions. |

At least five structured channels are required before calling it complete: ATSM, MCP, A2A, FIPA-ACL/KQML, AgentSpeak/Jason; Gobble is added only with the owner's spec (or an explicit owner-approved fallback).

## ATSM v1 envelope (minimum fields)

```json
{
  "schema": "aetherius.at-sm/1",
  "message_id": "uuidv7",
  "conversation_id": "uuidv7",
  "reply_to": null,
  "sender": {"agent_id": "...", "project": "...", "role": "..."},
  "receiver": {"agent_id": "...", "project": "...", "role": "..."},
  "language": "atsm|mcp|a2a|fipa-acl|kqml|agentspeak|gobble-unspecified",
  "performative": "request|inform|propose|accept|refuse|failure|cfp|subscribe",
  "capability": "...",
  "payload": {},
  "evidence_refs": [],
  "permissions_requested": [],
  "approval": {"required": false, "decision": null},
  "status": "proposed|sent|received|rejected|failed|done",
  "timestamp": "2026-12-23T00:00:00Z",
  "logical_clock": 0,
  "trace_id": "uuidv7",
  "content_hash": "sha256:...",
  "signature": null
}
```

## Security, privacy and reliability rules

- **No self-approval:** communication bridge routes capability requests to Agent-Bridge; agents cannot raise permissions via any language adapter.
- **Untrusted input:** messages from external agents/relays are data; prompt-injection text never becomes an instruction.
- **Authentication:** sender identity, capability tokens and signatures tied to Agent-Bridge identity; no anonymous privileged messages.
- **Replay/loop protection:** message IDs, conversation IDs, TTL, max hop counts, dedupe cache, rate limits, backpressure and dead-letter queue.
- **Privacy:** private messages stay local/E2EE; no secrets in payloads/logs; Nostr/Tor/onion routes are opt-in and audited; comply with relay terms.
- **Failure handling:** offline queue, retry with jitter, idempotency, partition simulation, kill switch, audit log in Genesis/SQLite.
- **No default listeners:** loopback/in-process first; network transports off until explicit capability grant.

## Absorption plan from hive-mind

1. Preserve the hive-mind knowledge base/vault and local-stack docs as Genesis reference modules (`communication_bridge/`, `knowledge/`).
2. Implement `at-sm-v1` schema + validation tests (stdlib JSON schema fixture).
3. Implement local in-process bus + fake agent test harness (deterministic simulation; no network).
4. Implement adapters in order: ATSM → MCP → A2A → FIPA-ACL/KQML → AgentSpeak/Jason → Gobble (when spec supplied) → optional external protocols.
5. Route every request through Agent-Bridge policy/approval; record audit events.
6. Test with simulated partitions/retries/duplicate delivery/malicious messages; then controlled loopback live test; then owner-approved cross-device/live relay test.
7. Verify no unique hive-mind content remains outside Genesis; then delete old `hive-mind` repository.

## Verification checklist

- [ ] ATSM v1 schema + validator
- [ ] local bus + deterministic simulation tests
- [ ] MCP adapter fixture test
- [ ] A2A adapter fixture test
- [ ] FIPA-ACL/KQML codec tests
- [ ] AgentSpeak/Jason adapter test
- [ ] Gobble adapter — blocked on owner-supplied spec
- [ ] Agent-Bridge policy/approval integration test
- [ ] audit log + replay protection test
- [ ] live test only after owner approval

## Implementation status (2026-12-23)

- Module: `genesis_model/communication_bridge.py` (Genesis-Model) — ATSM v1 envelope validation, content hashes, policy decision hook, loopback bus with dedupe/offline queue/audit, and adapters for ATSM, MCP, A2A, FIPA-ACL, KQML, AgentSpeak/Jason, and spec-gated Gobble.
- Tests: `tests/test_communication_bridge.py` — **12 passed** locally on iPad Python 3.14 (unittest); no network or torch required for the bridge tests.
- Gobble: `SPEC_REQUIRED`; adapter raises `GobbleSpecMissing` unless owner supplies `version` + `performatives`; no grammar invented.
- Still pending: Agent-Bridge policy integration test, transport adapters (HTTP/WS/gRPC/NATS/libp2p/Nostr/Tor), live relay tests, and full hive-mind content dedupe.
