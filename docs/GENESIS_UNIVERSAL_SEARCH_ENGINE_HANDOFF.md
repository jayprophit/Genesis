# Genesis — Universal Search Engine + Blockchain/ZKP — structured AI handoff (derived)

> **Provenance:** derived on this device from the loaded portion of the ChatGPT conversation **"Custom Search Engine Guide"** (project *genesis*, https://chatgpt.com/g/g-p-6a99a5861f508191a4d132d9372577e3-genesis/c/6782835b-50d0-8006-9ce8-2c357fbf996a; visible date stamp Jan 24 2025 10:41 AM; absorbed 23 Dec 2026). The conversation contains its own **UNIVERSAL SEARCH ENGINE — MASTER PROJECT HANDOFF** (sections 1–80), reproduced in `docs/GENESIS_UNIVERSAL_SEARCH_ENGINE_CONVERSATION_2025-01-24.md`. This file is the derived handoff. Nothing is implemented; corrections from the chat are preserved.

## 1. Identity
- **Conversation:** "Custom Search Engine Guide" (project genesis).
- **Subject:** Universal Search Engine + AI Research Assistant, plus optional custom blockchain / zero-knowledge / encryption research.
- **Related actions/absorptions:** AC-11 (Universal Multi-Layer Web & Quantum AI System — Universal Knowledge & Computation Browser, LayerPlugin SDK, `layer://`, provenance/contradiction engines), AC-17 (protocol registry/kernel), AC-08 (cloud fabric/provider verification), AC-03 (Encrypted OS), AC-13/AC-14 (Codex workflow), AC-15 (evidence classes/honesty).
- **Repos (from other docs):** Aetherius-OS, Genesis, Genesis-Model, Genesis-World, Aetherius_One, Agent-Bridge, IDE-Workspace, Pi-Agent.

## 2. Executive summary
A federated + metasearch + independent-index hybrid search and research platform that queries many engines, databases, archives, repositories and specialist systems, normalises results with full provenance, deduplicates, ranks on multi-factor evidence, builds an evidence graph, applies epistemic labels (FACT…CONSPIRACY CLAIM/FICTION/AI INFERENCE), and exposes search as an AI tool/API with citations and raw-result visibility. Specialised domains: academic/scientific, books, patents, code, CAD/3D/engineering, blueprints, media, biology, chemistry/materials, food/nutrition (incl. "alkaline" with correction), fitness, natural-vs-synthetic comparisons, species/life, prehistory, ancient history, archaeology, historical maps, geospatial, Arctic, Antarctica, Hollow Earth/Agartha and "beyond the ice wall" as evidence-classified research categories, cryptozoology, government archives, redacted/declassified document cataloguing (Redaction Evolution; NOT defeating redactions), deep web (legitimate), optional isolated Tor gateway, configurable conceptual web layers L0–L8+, legal torrents, personal/offline search, distributed specialist nodes, reward contributions, quality metadata and content-rights tracking. Optional blockchain layer: off-chain bulk data with on-chain hashes/checkpoints/snapshots/attestations/rewards/governance; Bitcoin as reference (not blind clone); proposed search-specific opcodes; layered consensus research (validator finality + index contribution + data availability + identity/reputation + attestations + ZK privacy), benchmarked against existing chains; real ZKP systems (zk-SNARK/STARK/Bulletproofs/Plonk/Halo family); modern cryptography (AES-256-GCM, ChaCha20-Poly1305, TLS1.3, SHA-256/3/BLAKE, Ed25519, X25519, Argon2id, HKDF, optional PQC); private query router so queries are not on a public chain. Development phases 1–10, monorepo structure `universal-search/`, API endpoints, connector interface, frontend components, next-chat instruction (audit spec, verify named services/APIs/licensing, produce architecture/schemas/connector spec/ranking algorithm/API spec/threat model/blockchain spec/ZK architecture/UI IA/repo structure/Docker env, then MVP).

## 3. Confirmed requirements (from §1–80 of the conversation handoff)
1. Hybrid federated+metasearch+independent-index model; query reaches listed source categories; common schema; provenance retained (original provider identity never removed).
2. Extensible result types (documents/books/papers/patents/code/CAD formats/media/maps/government/archaeology/entities etc.) without redesign.
3. Research legitimate access for major engines (API/search API/partner API/RSS/public index/licensed data/crawl permission/none); don't assume HTML scraping permitted.
4. Study SearXNG/YaCy/MetaGer architectures/licenses; don't blindly copy.
5. Decentralised search research (Presearch, YaCy, IPFS, DHT, distributed indexes, content-addressed storage, federated nodes); optional incentive/reward design with token economics separate from relevance (no pay-to-rank truth).
6. Privacy modes (NORMAL/PRIVATE/NO-HISTORY/LOCAL-ONLY/ANONYMOUS-FEDERATED/RESEARCH/ACADEMIC/ARCHIVE); user control of history.
7. Academic connectors (Google Scholar, BASE, PubMed, PMC, Crossref, OpenAlex, Semantic Scholar, arXiv, DOAJ, CORE, Europe PMC, Science.gov, NASA ADS, CERN, institutional repos; commercial only per licence); fields and evidence-type distinction.
8. Books/libraries/documentation respecting copyright.
9. Patent search mode with family/prior-art graphs; patent ≠ scientific proof.
10. Code/software search with filters, licence respect, explanation/reuse assistance.
11. CAD/3D/engineering search with formats, filters, optional 3D preview.
12. Blueprints/schematics/technical design with conceptual-vs-certified distinction.
13. Media search with licences.
14. Biology/medical search with evidence levels.
15. Chemistry/materials properties.
16. Food/nutrition taxonomy and fields (FoodData Central etc.).
17. "Alkaline" foods retained but corrected (pH/PRAL vs popular claims; no established blood-pH-change claim).
18. Exercise/fitness database with fields.
19. Natural vs synthetic comparison engine (generic; no automatic preference).
20. Species/life taxonomy search with fields; recognised databases.
21–24. Prehistory, ancient history, archaeology, historical/modern maps with geospatial layers and legitimate sources.
25. Geospatial search with privacy respect for sensitive facilities/individuals.
26–30. Arctic, Antarctica (primary records + modern science), Hollow Earth/Agartha + "beyond the ice wall" searchable with **evidence classification** (VERIFIED…UNVERIFIED etc.), cryptozoology (no automatic proven/impossible).
31. Government archives fields (agency, document, date, classification/declassification status, FOIA release, redaction present, source URL, document ID).
32. **Redacted document search = detect and catalogue redaction, NOT defeat it**; functions list; **Redaction Evolution** comparing official releases.
33. Declassified search filters; prefer original official repositories.
34. Deep web = legitimate unindexed content; connectors/APIs, no auth bypass.
35. Tor = isolated optional legal research subsystem via security gateway → isolated Tor worker → sanitizer → content classifier → metadata → main index; malware scanning/quarantine; strict content policy.
36. Configurable conceptual web layers L0–L8+ (not folklore as networking fact).
37. Legal torrents/public downloads only; display licence/hash/size/seeders/source; no piracy indexing.
38. AI assistant integration as a tool; full pipeline with citations and provenance; never hide sources.
39. Query-router pipeline + examples.
40. Search modes navigation list.
41. Universal Result schema fields (+extensible provider metadata).
42. Duplicate detection (canonical URL, SHA-256, SimHash, MinHash, embeddings, title similarity, fingerprints); one card with multiple providers.
43. Multi-factor ranking; factual reliability separate from popularity; don't average provider ranks.
44. Evidence graph (claim→sources→supports/contradicts/references→primary evidence); synthesis statements like "supported by N independent sources".
45. Epistemic labels on results/syntheses (FACT, OBSERVATION, PEER-REVIEWED FINDING, SCIENTIFIC CONSENSUS, HYPOTHESIS, THEORY, HISTORICAL ACCOUNT, PATENT CLAIM, ANECDOTE, UNVERIFIED CLAIM, CONSPIRACY CLAIM, MYTHOLOGY, FICTION, AI INFERENCE).
46. Generic comparison engine with dimensions.
47. Transparent provenance card fields.
48. Blockchain layer optional: record only hashes/checkpoints/provenance/node identities/signed manifests/snapshots/attestations/rewards/governance/releases/versions; bulk data off-chain.
49. Bitcoin studied as reference; no clone-and-rename; clean implementation + licensing decisions.
50. Proposed opcodes (OP_CONTENT_HASH, OP_INDEX_COMMIT, OP_SOURCE_ATTEST, OP_NODE_REGISTER, OP_DATASET_ROOT, OP_LICENSE_HASH, OP_PROVENANCE, OP_REWARD_CLAIM, OP_ZK_VERIFY, OP_GOVERNANCE, OP_INDEX_VERSION); consensus-critical code deterministic.
51. Consensus research list with maturity caveats (incl. conceptual Proof-of-X ideas).
52. Proposed layered consensus direction (finality, index contribution, data availability, identity/reputation, public attestation, privacy) benchmarked vs existing chain.
53. Real ZKP systems research (zk-SNARKs, zk-STARKs, Bulletproofs, Plonk, Halo) and appropriate uses; AES ≠ ZKP.
54. Modern cryptography list; OS key management; never hard-code keys; PQC optional future.
55. Privacy architecture: private query router, optional local history, only public commitments on chain.
56. Security program list; strong isolation for Tor/deep-web components.
57. Storage stack (PostgreSQL, OpenSearch/Elasticsearch, Redis, S3/MinIO, pgvector/Qdrant, Neo4j/graph alternative, optional IPFS, chain).
58. Modular crawler connectors with standard interface methods.
59. API endpoint list.
60. `universal_search(...)` tool schema with autonomy + manual overrides.
61. Frontend stack and components.
62. Result UX example.
63. AI research mode pipeline.
64. Personal search separate from public index unless shared.
65. Offline search local indexes and local models.
66. Distributed specialist nodes + aggregator.
67. Reward network contributions (not raw query volume); anti-Sybil/anti-spam.
68. Quality metadata per source.
69. Content rights/licence taxonomy incl. UNKNOWN/PAID.
70. Future capability extension points (voice, reverse image, video, audio fingerprint, OCR, equation/chemical/protein/DNA/patent similarity, CAD/3D shape, semantic code, geospatial, timeline, KG, multilingual).
71. Natural-language multi-source query example.
72. Multimodal query modes and examples.
73. Knowledge graph entity types and relationships.
74. Historical versioning preserved where legally permitted.
75. PAST/PRESENT/FUTURE support with future categories distinguished.
76. Corrections list (AES≠ZKP; not all results on-chain; no hard-coded keys; scraping permission; dark-web legality/safety; don't defeat redactions; deep≠dark web; conspiracy ≠ fact; patent ≠ validity; Proof-of-X maturity).
77. Development phases 1–10.
78. Monorepo repository structure.
79. Final product vision and central principle ("Search broadly, preserve provenance, compare evidence, clearly distinguish facts from claims, and allow the user to inspect the original sources").
80. Next-chat instruction: audit, verify services/APIs/licensing, produce architecture/schemas/connector spec/ranking-evidence algorithm/API spec/threat model/blockchain spec/ZK architecture/UI IA/repo structure/Docker env, then MVP; modular providers, open-source/local-first, don't omit specialist categories.

## 4. Decisions / corrections made
- Federated + metasearch + independent index hybrid, not a Google clone.
- Provenance and multi-provider attribution mandatory; dedupe to one card.
- Evidence graph + epistemic labels + comparison engine.
- Search-as-tool for AI assistant with citations; no hiding sources.
- Optional blockchain only for commitments/attestations; bulk off-chain; benchmark before production.
- ZKP = real ZK systems; encryption ≠ ZKP; modern crypto only.
- Privacy by data minimisation; private query router.
- Redaction detection/cataloguing only; Redaction Evolution via official releases.
- Deep web legitimate ≠ dark web; Tor isolated optional legal research.
- Specialist domains retained with evidence classification.
- Reward useful contributions not query volume.
- From §76 corrections: retain ideas but implement correctly.

## 5. Current implementation state
Nothing implemented/verified. No code, tests, commits, or repo audit in loaded portion. No API keys/credentials.

## 6. Gap analysis (fresh)
- No verification pass yet on named engines/services/APIs/licensing (many historical names).
- No schemas (Result, Source, Evidence, Connector, Provider) created; no DB/search/graph schema.
- No ranking/evidence algorithm spec; no duplicate-detection thresholds.
- No connector interface implementation; no rate-limit/auth handling per provider.
- No threat model; no Tor gateway design detail; no sandbox/quarantine pipeline implementation.
- No blockchain/ZKP architecture beyond research notes; no benchmark plan vs existing chains.
- No AI research pipeline implementation; no citation/uncertainty rendering.
- No frontend IA/UX; no offline/local-search stack; no distributed node protocol.
- No tests, CI, Docker env.
- Potential overlaps with AC-11 (layer plugins/provenance), AC-17 (protocols), AC-08 (provider verification), AC-03 (security) not yet reconciled.

## 7. Open questions
- Which 3–5 legitimate connectors for MVP (with API/licence verification)?
- Which search/index engines (OpenSearch vs alternatives) and vector/graph DB choices?
- Which AI models/embeddings for local-first operation?
- Evidence-label taxonomy alignment with AC-15 (E0–E7)/AC-16 emoji statuses vs §45 labels here?
- How does Universal Search relate to AC-11's Universal Knowledge & Computation Browser (same product or layers)?
- Will blockchain/ZKP layer be pursued (research) or deferred?
- Tor subsystem jurisdiction/legal policy.

## 8. Outstanding TODOs
**P0:** audit spec; verify named services/APIs/licences; decide canonical schema set + evidence label taxonomy (reconcile with AC-15/AC-11); threat model; MVP scope.
**P1:** build MVP (search UI, backend API, 3–5 legitimate connectors, Result schema, dedupe, source labels, basic ranking); connector interface; CI/tests; Docker dev env.
**P2:** specialist connectors (academic, patents, code, books, CAD, government); AI research pipeline (query planner, rerank, summaries, citations, cross-source comparison, evidence classification); knowledge graph; evidence graph.
**P3:** multimodal, OCR, 3D preview, maps; privacy modes, local/offline/personal search, distributed nodes, rewards; experimental blockchain + ZK research; isolated Tor gateway; licence/redaction-evolution features.

## 9. Recommended next actions
Follow §80: audit + verify services first; produce architecture/schemas/connector spec/ranking algorithm/API spec/threat model/blockchain & ZK specs/UI IA/repo structure/Docker env; then implement MVP with tests, local-first, modular providers, keeping specialist categories in roadmap.

## 10. Important constraints
Provenance retention; multi-provider attribution; no hidden sources; don't defeat legitimate redactions; deep≠dark web; dark-web material only legal/safe and isolated; no piracy; patents ≠ proof; conspiracy/claims labelled; patents/mythology/fiction distinguished; don't store bulk results on-chain; no hard-coded keys; AES≠ZKP; don't assume scraping allowed; respect copyrights/licences; privacy/data minimisation; Tor isolation; reward relevance; verify before TESTED/VERIFIED; no secrets in docs.

## 11. Provenance
- Conversation URL above (loaded 2026-12-23 via authenticated browser). Visible stamp: Jan 24, 2025 10:41 AM (overview); handoff request date not shown.
- Absorbed transcript incl. compiled handoff §1–80 and earlier prototype outline: `docs/GENESIS_UNIVERSAL_SEARCH_ENGINE_CONVERSATION_2025-01-24.md`.
- Named references in chat include many engines/databases/sources requiring verification (Google, Bing, SearXNG, YaCy, Presearch, PubMed, OpenAlex, Crossref, arXiv, Google Patents, USPTO, WIPO, Lens, GitHub, GrabCAD, Thingiverse, Sketchfab, Openverse, Wikimedia Commons, PubMed, PubChem, NIST, FoodData Central, OpenStreetMap, CIA/FBI/NSA archives, etc.).
- No repo paths, commits, tests, or credentials in loaded portion.
- Cross-references: AC-11, AC-17, AC-08, AC-03, AC-13, AC-14, AC-15.

## 12. Handoff instructions to the next AI
Inherit; don't just describe concept; audit spec and verify named services/APIs/licensing before building; produce architecture/schemas/specs listed in §80; begin MVP small with legitimate connectors and tests; keep specialist categories; honour corrections and constraints; preserve provenance/evidence labels; ask owner only for genuine decisions/authorisations.
