# Genesis — Financial Intelligence System — structured AI handoff (derived)

> **Provenance:** derived on this device from the loaded portion of the ChatGPT conversation **"Financial AI System Build"** (project *genesis*, https://chatgpt.com/g/g-p-6a99a5861f508191a4d132d9372577e3-genesis/c/69ec948b-47a8-83eb-ad10-1f7db773d9be, visible stamps Apr 25 and Sep 17). The conversation contains its own compiled 50-section handoff (reproduced in `docs/GENESIS_FINANCIAL_INTELLIGENCE_CONVERSATION_2026-04-25.md`). This file is the derived working-state handoff. Nothing is implemented; the Python tool call that emitted the prototype tree never ran (no files/zip created).

## 1. Identity
- **Conversation:** "Financial AI System Build" (project genesis), URL above.
- **Domain:** Genesis Financial Intelligence System / Financial Master AI subsystem — part of the larger Genesis ecosystem; existing Genesis repository/local folder is authoritative.
- **Attachments mentioned in chat:** a DeepSeek financial master-AI conversation text file (not retrieved).
- **Related repos (from other absorbed docs):** Aetherius-OS, Genesis, Genesis-Model, Genesis-World, Aetherius_One, Agent-Bridge, IDE-Workspace, Pi-Agent.

## 2. Executive summary
A unified financial operating layer *inside* Genesis covering cash, fiat/forex, crypto, stocks/ETFs/shares, bonds/gilts, funds/REITs, commodities/precious metals, staking, yield, DeFi, NFTs (future instruments) with automated & manual trading, portfolio management, paper trading, backtesting, AI research and carefully controlled execution. Architecture = cooperating engines (Capital, Portfolio, Trading, Yield, Risk, AI Intelligence, Execution, Learning/Simulation) with the non-negotiable rule **AI never bypasses the deterministic risk engine**, modes **Research → Paper → Live** (LIVE disabled by default; explicit user approval; staged progression), a global emergency stop, provider-neutral adapters (ExchangeAdapter, BrokerAdapter, DeFiAdapter, WalletAdapter, YieldProvider), encrypted secrets/API keys without withdrawal permission, PostgreSQL ledger + event-driven services, web/mobile/desktop UI via versioned API, Docker/cloud deployment, observability, testing (mocked in CI), reconciliation, monetisable tiers with tenant isolation, compliance caution, and Codex audit-first integration into the existing Genesis repo.

## 3. Confirmed requirements (from the handoff)
1. Start small (£1/day example → £31 + £9 reserve within ~£40; all amounts configurable and scalable £1 → £100,000+ by capital, fees, min order sizes, risk).
2. BTC accumulation loop (FIAT→BTC→working capital→BTC-denominated trades→back to BTC→grow BTC); multi-denomination performance reporting (native, BTC, GBP, USD, EUR, chosen currency).
3. Multi-engine separation (Capital, Portfolio, Trading, Yield, Risk, AI Intelligence, Execution, Learning/Simulation).
4. Research → Paper → Live modes; LIVE default off; strategy progression: research → backtest → walk-forward → out-of-sample → paper → risk validation → user approval → limited live → monitor → gradual scaling.
5. AI proposes only; deterministic Risk Engine + Policy Engine gate every action; AI cannot modify its own live risk limits or self-promote.
6. Self-learning infrastructure (regime/trend/volatility/anomaly, features, strategy gen/eval, portfolio optimisation, risk forecasting, attribution, RL/supervised/unsupervised/ensembles, experiment tracking, model registry, feature store, dataset/model versioning, reproducible training, champion/challenger) with controlled promotion.
7. Deterministic risk controls: max trade/position/exposure per asset/class/correlated; portfolio limits; max leverage (default off); stop loss/take profit/trailing; max daily/weekly loss; max drawdown; volatility/spread/slippage/liquidity limits; minimum reserve; exchange/counterparty/stablecoin exposure; concentration limits; circuit breakers; global emergency stop preserving history.
8. ExchangeAdapter capability interface (get_markets/get_ticker/get_orderbook/get_candles/get_balance/get_positions/place_order/cancel_order/get_order/get_open_orders/get_trade_history) provider-neutral.
9. Secret handling: never commit API keys/secrets/private keys/seed phrases/passwords; env vars (dev) / encrypted store / cloud secret manager; trading enabled with withdrawals disabled where supported; IP allowlists; key rotation; least privilege; audit logging.
10. BrokerAdapter separate; Fiat engine (GBP/USD/EUR+, cash, savings, interest, FX, forex paper/live via regulated providers, money market, bonds/gilts, cash equivalents; nominal/real return, fees, FX costs, spread, tax-relevant records, risk).
11. Stocks/fractional shares/ETFs/index funds/dividends; investment vs active trading distinction; portfolio quantities, cost basis, value, realised/unrealised P&L, dividends, fees, FX impact, total return.
12. Bonds/gilts modelling (maturity, coupon, yield, duration, credit risk, rate sensitivity).
13. Physical-world assets (gold/silver/platinum/palladium/commodities) with representation classes and counterparty/ownership risk distinction.
14. YieldProvider + yield comparison (provider, asset, APR/APY, fixed/flexible, lock, min/max, compounding, withdrawal conditions, counterparty risk, jurisdiction, regulatory status, timestamp); projections separate from guarantees; no hard-coded historical rates.
15. Compound-interest engine (simple/compound, daily…annual, variable rates, recurring deposits, withdrawals, fees, inflation-adjusted, tax-aware sims; scenario comparison).
16. Staking subsystem with validator/lock/unbonding/slashing/custody/rewards/reinvestment and simulation before live.
17. DeFi adapters (lending/borrowing/staking/LP/farming/collateral/swaps/positions/wallets) with risk analysis (smart contract, oracle, bridge, depeg, liquidation, impermanent loss, governance, protocol, wallet compromise).
18. Flash loans research/simulation only initially; NFTs secondary (education/tracking, no guaranteed income claims); mining research calculator (no profitability assumption).
19. Manual trading training/paper environment + trading journal (thesis, entry, stop, target, size, result, fees, chart refs, mistakes, lessons) feeding analytics.
20. Backtesting realism (fees, spread, slippage, latency, min order, tick size, liquidity, partial fills, funding, borrow costs, outages), metrics (CAGR, total/BTC/fiat returns, vol, Sharpe, Sortino, max DD, win rate, profit factor, expectancy, avg win/loss, exposure, turnover, fees, slippage), bias guards (look-ahead, survivorship, leakage, overfitting).
21. PostgreSQL schema entities (User…FeatureEntitlement list in transcript §25), migrations, auditable financial history; event types list.
22. Web dashboard sections/widgets; mobile via API only; desktop via Genesis; versioned REST API paths documented with OpenAPI.
23. Security program (least privilege, encryption, MFA-ready, RBAC, session, rate limits, validation, CSRF, headers, dependency scanning, SAST, container scanning, audit logs, anomaly monitoring, rotation, idempotent orders, replay protection, signed traceable events, backup/restore).
24. Docker services (API, worker, scheduler, PostgreSQL, Redis, web, monitoring; Dockerfile/compose/.env.example/health checks/volumes; no real secrets in images); cloud portable dev/staging/prod; IaC, managed PG/secrets, object storage, registry, CI/CD, logging/metrics/alerts/backups; do not go live just because it builds.
25. Observability (logs, metrics, traces, health endpoints, order latency, API errors, bot status, risk events, model version, reconciliation status).
26. Testing (unit/integration/adapter contract/API/DB/strategy/backtests/paper/risk/security/UI/E2E; mock external APIs; never real trades from CI); reconciliation internal ledger vs providers with alerts.
27. Monetisation architecture (Free/Pro/Advanced/Business/Enterprise-API separation from execution code; listed feature tiers; never promise guaranteed returns); multi-tenant isolation.
28. Compliance: auditability, consent, privacy, retention, export, deletion, terms/versioning, risk disclosures; determine UK/jurisdictional requirements before offering execution/advice/custody/regulated services.
29. Existing Genesis repo authoritative; do not create another repo; Codex audit first; do not duplicate; conceptual module placement illustrative only (`services/finance/...`, `packages/*_adapters`, etc.).
30. First Codex stage audit-only docs under `docs/finance/` (REPOSITORY_AUDIT, GAP_ANALYSIS, ARCHITECTURE, DATA_SCHEMA, SECURITY_MODEL, IMPLEMENTATION_PLAN) classifying EXISTS/PARTIAL/MISSING/DUPLICATE/REPLACE/REUSE/FUTURE.
31. Git workflow: clean repo, commit/back up, branch `feature/genesis-financial-intelligence`, small commits, tests, PR/review before merge.
32. Implementation order Stage 0–12: audit → financial domain foundation → simulation → risk engine → strategy engine → backtesting → AI research → first real provider (read-first) → yield/staking → traditional finance → DeFi → full applications → commercial platform.
33. Corrections: revalidate all provider fees/APYs/availability/rates/regulations; do not encode old numbers as truth.
34. No profit guarantees; evaluate net of fees/spread/slippage/funding/tax/latency/opportunity cost/risk.
35. Design philosophy: Observe→Understand→Simulate→Learn→Recommend→Risk-check→Execute→Monitor→Reconcile→Learn; real-money control bounded by deterministic policies and user permissions.
36. Next chat: inspect actual Genesis repo; produce Requirement/Existing component/Status/Reuse/Modify/New component/Priority matrix with COMPLETE/PARTIAL/MISSING/DUPLICATE/DEFERRED; never delete functionality just for cleanliness.
37. Final vision: unified financial system across all asset classes, personal finance, portfolio, auto-investing, manual trading education, paper trading, algo trading, AI analysis, risk, yield, compounding, research, controlled execution; start small, scale without redesign.

## 4. Decisions made / recommended
- Integrate into existing Genesis repo via Codex audit-first; branch; staged delivery.
- Deterministic risk/policy engine between AI and execution — non-negotiable.
- Paper trading default; LIVE disabled by default with explicit enablement, limits, kill switch, audit, idempotent orders, encrypted keys, no-withdraw exchange keys.
- Research→Paper→Live progression gated by validation + user approval.
- Provider-neutral adapter interfaces (exchange/broker/DeFi/wallet/yield).
- PostgreSQL ledger + event-driven services; API-first; web/mobile/desktop separation.
- Docker/cloud portability; observability; reconciliation; tests with mocks only.
- Monetisation tiers isolated from execution code; tenant isolation; compliance review before regulated service; no guaranteed returns.
- Revalidate historical facts; never force the illustrative folder structure.

## 5. Current implementation state
Nothing implemented. The prototype Python tool call failed (tool unavailable), so no files or zip were created — the code block in the conversation is unexecuted illustrative scaffolding only (Flask stub, random-choice AI "brain", print-only bots/adapters, Docker/k8s sketches). Earlier DeepSeek conversation attachment not retrieved. No repo inspection was performed in this chat.

## 6. Gap analysis (fresh)
- No Genesis repo audit/matrix yet (must be first).
- No financial domain schemas/migrations yet; no ledger design in detail; no accounting rules (fees, taxes, cost basis methods) specified.
- No concrete risk rule schema; no backtest engine; no simulation environment; no paper ledger.
- No data sourcing plan (market data vendors/APIs, exchange/broker providers, licensing).
- No AI model/feature-store design; no promotion process detail beyond champion/challenger outline.
- No incident/rollback runbook; no failover.
- No clear live-approval UX/authorisation flow; no multi-user auth spec; no key management implementation.
- No reconciliation algorithm detail; no alerting thresholds.
- No compliance mapping (UK FCA etc. not assessed); no terms/risk-disclosure drafts.
- No provider facts verified (fees/APYs/availability historical and must be revalidated).
- No testing suite; no CI setup; no Dockerfiles; no API specs.

## 7. Open questions
- What already exists in the Genesis repo (audit) to reuse vs add.
- Which jurisdiction(s) and what regulated status (investment advice/execution/custody) apply for commercial launch.
- Which first exchange/broker/provider for Stage 7 read-only adapter.
- Which local database architecture already exists in Genesis.
- Which AI model stack and inference policy (local vs cloud) for research engine.
- Which tax/accounting treatment defaults (UK-specific cost basis etc.).
- Whether to monetise via subscription/API/other; which entitlements.

## 8. Outstanding TODOs
**P0:** Codex audit + repo matrix; security model; risk/policy engine spec; schema design; git branch/checkpoint; compliance scoping question to owner.
**P1:** Financial domain foundation (entities/migrations/ledger); paper trading + market data abstraction; risk engine implementation; backtesting; strategy engine (DCA/BTC accumulation/rebalance/grid sim); API contracts + OpenAPI.
**P2:** AI research (features/regimes/experiments/model registry/champion-challenger); first real provider read-only then sandbox; yield/staking; compound interest engine; reconciliation; observability; tests; Docker dev stack.
**P3:** Traditional finance (broker adapter, stocks/ETFs/bonds/forex); DeFi adapters/analytics (flash loans sim only); NFTs/mining research; mobile/web/desktop UI; commercial platform (tiers/billing/multi-tenancy/compliance tooling).

## 9. Recommended next actions
Stage 0 audit (existing repo; read-only docs under docs/finance/ if compatible), produce requirement matrix; confirm compliance scope; then Stages 1–4 (domain → simulation → risk → strategies) before any live provider connection (Stage 7 read-only).

## 10. Important constraints
No guaranteed returns; AI cannot bypass deterministic risk/policy; LIVE off by default; permanent emergency stop preserving history; secrets never in code/logs/images; exchange keys no-withdraw + IP allowlists + rotation; live only via explicit user approval after validation; provider info to revalidate; no duplicate systems in Genesis; don't delete existing functionality; check legal/regulatory obligations before offering regulated services; no real trades in tests/CI; no financial claims from prototypes.

## 11. Provenance
- Conversation URL above (loaded 2026-12-23; stamps Apr 25 and Sep 17). Absorbed transcript: `docs/GENESIS_FINANCIAL_INTELLIGENCE_CONVERSATION_2026-04-25.md`.
- Referenced in chat: a DeepSeek "financial master AI" conversation file (not retrieved); prior financial discussions (not in loaded portion).
- No repo paths, commits, tests, provider credentials in loaded portion. Tool failure note belongs to ChatGPT's own environment; no files generated.
- Cross-references: AC-13 (procurement/logistics/robotics integration & Codex workflow), AC-08 (Cloud Fabric), AC-03 (Encrypted OS), AC-12 (project assessment/rights/governance), AC-06 (AI business/QA/contracts).

## 12. Handoff instructions to the next AI
Read this and the transcript; do not assume implementation; inspect Genesis first; follow the Stage 0–12 order; maintain Research→Paper→Live separation and deterministic risk gating; use the Codex report format from AC-13; revalidate provider facts; never promise profits; keep secrets out of code; ask the owner only for genuine decisions/authorisations/legal acceptance.
