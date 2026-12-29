# Local runtime admission and workspace identity

Base: 7674cb0677bfd23983eaba1614c54ebb31bc71cc.

Actual unchanged-module reproduction: caller-supplied correct="false" was
rejected late, after identity cycles advanced to 1, a durable SQLite memory
row was inserted and cycle-1 allocated. Replacing the runtime workspace
directory with a symlink let the read tool read a synthetic outside fixture
because each tool context resolved the replacement as its new workspace.
Nine new tests against exact prior runtime, Hive and tool modules produced
14 assertion failures and two errors. Existing path escape and missing
approval denials are retained as positive controls.

Runtime admission now validates goal, finite bounded confidence, explicit
boolean outcome and the finite numeric pair consumed by its existing virtual
fixture before allocating work. It checks the initially held workspace
directory identity before cycle, local-tool or optional-agent entry. Standalone
ToolContext pins a real existing workspace directory and refuses a replaced
root. Path tools reject symlink/hard-linked/special file paths and intermediate
non-directories; list/search omit linked entries and do not inspect target
metadata. Reads and writes compare opened regular-file identity/link count;
write checks before truncation. Ordinary approved in-workspace writes and
existing traversal/approval denials still pass.

High-risk tools require an actual boolean True approval; a truthy object
cannot authorize. The approval callback gets detached arguments and tool
metadata. If it changes the proposed scope, dispatch refuses rather than
executing either version. Arguments require bounded typed JSON. Preflight
capability flags require explicit boolean values. The local deterministic
runtime now declares its actual scripted runtime scope and model_inference
not_executed, rather than requiring a fabricated local_model=true readiness
flag. It makes no trained-model or real actuation claim.

Scope: trusted-local filesystem checks with descriptor checks at the leaf;
not a kernel sandbox, hostile same-user TOCTOU protection through writable
parent directories, distributed security or authenticated authorization.
Portable symlink/hardlink fixtures use only disposable synthetic files and
skip explicitly if the platform cannot create them. ToolContext requires an
existing non-symlink workspace directory. This deliberately no longer follows
workspace links, including internal ones. An invalid cycle is rejected before
task mutation; unexpected failures after valid admission are still not atomic
across the runtime's stores. No external provider or external execution
qualified. The previous pytest tool tests require pytest, unavailable on
this local worker; new equivalent stdlib regression/positive controls and
runtime calculator/CLI tests are included in hosted CI.

All 123 atomic IDs and statuses remain unchanged. Three exact scoped
pre-mutation recovery-boundary tests supplement existing partial
GEN-REQ-0062-08. No independent acceptance or production claim.
