# Genesis security baseline

This document records implemented local controls and their limits. It is not a
security certification, legal opinion, or claim of production readiness.

## Implemented controls

- Tool calls validate bounded JSON arguments against registered schemas.
- The native agent instructs the model to treat tool outputs as untrusted data,
  not instructions or authorization, and stops instead of treating malformed
  native tool-call markers as an ordinary answer. These are prompt/runtime
  safeguards, not a guarantee against prompt injection or model misbehavior.
- Workspace file tools reject paths outside the selected workspace and refuse
  symlinks, special files, and hard-linked files.
- File writes and network requests require explicit approval; network access is
  disabled unless the caller opts in.
- The local Ollama adapter is restricted to loopback and exposes only
  workspace list/read/search tools.
- `ToolRegistry` records each completed tool call in an in-memory hash chain.
  Entries contain operation metadata and outcome codes, not arguments or
  outputs. `verify_audit()` checks chain integrity and `audit` returns a copy.
- The approval hook separately enforces owner-issued, request-scoped,
  one-time approvals for high-risk actions and verifies its own audit chain.

## Important limits

- The tool audit is volatile and process-local; it is not durable, remotely
  protected, or resistant to an attacker who can rewrite process memory.
- Local owner IDs and approval callbacks are not an authentication system.
- No production IAM, key management, tenant isolation, consent/data deletion
  workflows, incident response, compliance controls, or independent audit is
  established by these modules.
- Network-enabled `http_get` is not a general-purpose secure browsing or
  internet egress policy. Keep it disabled unless a trusted caller has a
  specific, reviewed need.
- Hash chaining detects inconsistent records; it does not prove who created
  them or prevent a privileged attacker from replacing the entire chain.

Before any public or multi-user deployment, define the threat model and
jurisdictions, add authenticated authorization and durable protected audit
storage, perform an independent security review, and obtain qualified privacy
and compliance review. Do not send secrets or personal data to model prompts
or logs unless an explicitly reviewed data-handling design permits it.
