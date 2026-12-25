# Licensing compatibility assessment — 2026-12-25

This is an engineering assessment, not legal advice. No licence was changed by the consolidation.

## Inspected source and destination licences
- **Genesis-Model** (`b5a66df...`): AGPL-3.0 (`LICENSE`), `pyproject.toml` declares `AGPL-3.0-or-later`.
- **Genesis destination**: AGPL-3.0 root `LICENSE`.
- **CryptoMonopoly** (`ed93a1c...`): MIT License, Copyright (c) 2025 Jonathan Powell.
- **football-card-game** (`07b965b...`): MIT License at root and `src/LICENSE`, Copyright (c) 2026/2025 Jonathan Powell.
- **Aetherius-OS destination**: AGPL-3.0-or-later default with Apache-2.0 foundation paths and finance/trading dual-commercial model in `LICENSING.md` / `docs/LICENCE-DECISION.md`.
- **LedgerLands** (`039961d...`): `LICENSE.md` explicitly declares **Proprietary License Notice — all rights reserved; private/proprietary unless a separate licence is explicitly applied by the owner**. Third-party dependencies retain their own licences.
- Existing destination `apps/LedgerLands/LICENSE.md` contains the same proprietary notice; imported snapshot `migrations/consolidated/ledgerlands/LICENSE.md` preserves it verbatim.

## Compatibility conclusions
1. Genesis-Model -> Genesis: AGPL source into AGPL destination; compatible. Attribution/history preserved.
2. CryptoMonopoly -> Aetherius-OS: MIT source into AGPL destination; MIT permits inclusion; MIT notice retained in snapshot. Note: source contains only `LICENSE` and `README.md`, no application implementation.
3. football-card-game -> Aetherius-OS: MIT source into repository with MIT app directory; existing `apps/football-card-game/LICENSE` preserved; snapshot retains both MIT notices.
4. LedgerLands -> Aetherius-OS: **proprietary source must retain an explicit licensing boundary**. Keep `apps/LedgerLands/LICENSE.md` and the imported snapshot's `LICENSE.md` proprietary, and do not represent LedgerLands as AGPL-licensed unless and until the owner explicitly relicenses it. Any distribution combining AGPL and proprietary LedgerLands needs owner/counsel decision. No silent relicensing performed.

## Third-party dependency obligations
- LedgerLands `package.json` declares `"license": "UNLICENSED"` and devDependencies (8); workspace packages are `@ledgerlands/*`.
- football-card-game `package.json` is MIT with dependencies `react ^17.0.2`, `react-dom ^17.0.2`, `react-scripts 4.0.3`, `typescript ^4.1.2`; their upstream licence notices must be preserved.
- Genesis-Model pyproject dependencies: `torch>=2.2`, `numpy>=1.24` (BSD-style upstream licences); preserve notices on distribution.
- Full transitive dependency licence/SBOM audit is outstanding and should be completed before public distribution.

## Owner decision required
LedgerLands licensing boundary/relicensing (retain proprietary boundary, dual-license, or explicitly relicense owner-controlled portions) requires explicit owner authorization. No licence change was made.
