# Genesis — AI handoff TODO list (canonical direction corrected 2026-12-26)

> **Canonical direction:** **Genesis is the canonical AI project** and the canonical destination.
> `Genesis-Model` was a separate model-layer repository that has been absorbed into `genesis_model/`
> in this repository. The earlier 2026-12-23 note claiming Genesis-Model was the canonical repo was
> historical and incorrect; it is preserved verbatim for provenance in
> `docs/historical/TODO_AI_HANDOFF_SUPERSEDED_2026-12-23.md` and Git history.

- [x] Correct canonical-direction statements in `README.md` and this TODO (TASK-GEN-001).
- [x] Preserve the superseded notice verbatim in `docs/historical/` (precedent preserved).
- [x] Keep the migrated `genesis_model/` package as the model/runtime subtree; verify imports and
      runtime smoke tests via `tests/test_canonical_direction.py` and `tests/test_runtime_integration.py`.
- [ ] Apply estate Decentralised Data Policy (`DECENTRALISED_DATA_POLICY.md`): all persistent app/project data on-chain or Nostr; private data encrypted; no central app DB.
- [ ] Apply estate Governance/Compliance policy (`GOVERNANCE_AND_COMPLIANCE.md`): restricted/standard/unrestricted + KYC/no-KYC modes, consensus gating and hard invariants; legal rule packs/KYC provider pending.
- [ ] Apply estate onboarding/Network ID policy (`ONBOARDING_AND_NETWORK_ID.md`): unique AI permit at username + OS ID + government-ID commitment -> Network ID required only for payments; browser/everyday not required; real KYC/provider, attestation and legal review pending.
