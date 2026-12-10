# QUANT90: System Architecture

**Phase 1 deliverable. Draft v0.1, 9 Dec 2026.** Paper testing only. No bookmaker accounts, no wagering, no real money.

## 1. Design principles

1. **Python computes, Claude orchestrates.** Every probability, price and metric comes from deterministic, tested Python. Claude plans runs, calls agent tools, reads their structured outputs and writes the narrative. Claude never produces a number that isn't traceable to a computed record.
2. **Every observation is provenance-stamped.** Source, provider record ID, `observed_at`, `retrieved_at`, `valid_as_of`, freshness status and licence tag. A value without provenance can't enter the feature store.
3. **Point-in-time correctness.** Everything is stored as an append-only history keyed by the time it became known. Features for a match are built with an `as_of` timestamp and can only see rows known before it. Backtests assert this on every fold.
4. **Independent vs market-informed estimates stay separate.** Two model families, stored and reported side by side, never silently blended.
5. **Abstain by default when inputs are weak.** Missing, stale or low-sample inputs produce an explicit abstention with reasons, not a weaker number.
6. **Disagreement is not an edge.** Model-vs-market gaps are reported with uncertainty and historical calibration, never labelled as value or opportunity.
7. **Sport-agnostic core.** Football-specific logic lives in a `sports/football` plug-in. The core (provenance, ledger, backtest, de-vig, metrics) knows nothing about goals.

## 2. Layered view

```
            ┌──────────────────────────────────────────────────────┐
            │  Claude orchestrator (research runs, report writing) │
            └───────────────┬──────────────────────────────────────┘
                            │ tool calls (JSON in / JSON out)
 ┌──────────────────────────▼───────────────────────────────────────────┐
 │  Agent layer (8 Python services, each a typed tool interface)        │
 │  A1 Odds  A2 Splits  A3 Stats/H2H  A4 News/Injuries/Lineups          │
 │  A5 Quant model  A6 Tactical  A7 Backtest  A8 Data quality & risk    │
 └──────────────────────────┬───────────────────────────────────────────┘
                            │
 ┌──────────────────────────▼───────────────────────────────────────────┐
 │  Domain core: market normaliser · de-vig · model registry ·          │
 │  feature builder (as_of) · metrics · prediction ledger               │
 └──────────────────────────┬───────────────────────────────────────────┘
                            │
 ┌──────────────────────────▼───────────────────────────────────────────┐
 │  Storage: SQLite → PostgreSQL (SQLAlchemy) · Parquet snapshots ·     │
 │  append-only ledger · model artefacts (content-hashed)               │
 └──────────────────────────┬───────────────────────────────────────────┘
                            │
 ┌──────────────────────────▼───────────────────────────────────────────┐
 │  Source adapters (one per provider, rate-limited, ToS-tagged)        │
 └──────────────────────────────────────────────────────────────────────┘

 Surfaces: FastAPI (read API) · Streamlit dashboard · Markdown/HTML daily report
 Scheduling: GitHub Actions cron → `quant90 run daily`
```

## 3. The eight agents

Each agent is a Python package with a typed interface (Pydantic models in and out), its own tests, and no direct access to another agent's storage. Claude calls them as tools; they can also run headless from the CLI so the system works without Claude.

| # | Agent | Inputs | Outputs | Notes |
|---|---|---|---|---|
| A1 | **Odds & market intelligence** | Odds adapters | Normalised price snapshots (opening, current, closing per bookmaker); overround; de-vigged probabilities (proportional, power, Shin); line-movement series | Closing = last snapshot before kick-off, flagged if the gap to kick-off exceeds a threshold |
| A2 | **Betting splits & sentiment** | Licensed splits providers only | Ticket %, money %, history, with provider, market, sample notes and timestamp | Never infers "sharp" or "professional" money. If no genuine source is configured it returns `unavailable`, not an estimate |
| A3 | **Football stats & H2H** | Results, xG, shots, corners, cards, player stats, referees | Last-5/10/20 form, home/away splits, H2H, rest days, congestion, travel distance, referee rates, all `as_of` | Rolling windows always exclude the target match |
| A4 | **News, injuries & lineups** | Injury/lineup APIs, news feeds | Availability records with status `confirmed`, `predicted` or `rumoured`; news items with source and timestamp | Predicted lineups are never stored as confirmed. Weather lives here too |
| A5 | **Quantitative modelling** | Feature snapshots from A3/A4/A6, prices from A1 | Score-grid and market probabilities per model, ensemble, uncertainty intervals, fair odds | Two output families: `independent` (no prices as input) and `market_informed` |
| A6 | **Tactical matchup** | Formations, event data (StatsBomb, socceraction/kloppy) | Style descriptors (PPDA, possession, directness, set-piece share), formation matchup features | Only where event data exists; otherwise reports `not available` |
| A7 | **Historical backtesting** | Ledger, historical snapshots, closing prices | Walk-forward results: Brier, log loss, RPS, ECE, hypothetical ROI, CLV, drawdown, bootstrap CIs, drift | Benchmarks vs de-vigged market and naive baselines |
| A8 | **Data quality & risk audit** | Everything | Freshness checks, cross-source conflicts, leakage checks, coverage scores, abstention decisions, source health | Has veto power: a failed critical check blocks publication of that match |

### Orchestration flow (daily run)

1. **A8** checks source health and rate-limit budgets.
2. **A1** and **A3** pull fixtures and prices for the target window; **A4**, **A2**, **A6** enrich.
3. **A8** validates freshness, conflicts and coverage per match, and decides `proceed`, `partial` or `abstain`.
4. **A5** builds `as_of` features and runs the model registry for supported markets.
5. Predictions are written to the **ledger** (append-only, hashed) **before kick-off**.
6. **A7** scores settled matches from earlier runs and updates performance and drift tables.
7. **Claude** reads the structured outputs and writes the report, tagging each statement as **Fact**, **Estimate** or **Interpretation**, with sources.

Claude's role is bounded by a tool schema: it can request runs and read outputs but has no tool that writes probabilities or edits the ledger.

## 4. Data model (core tables)

| Table | Key fields |
|---|---|
| `source` | id, name, kind (api/dataset/scrape), licence, ToS status, rate limit, base URL |
| `observation` | id, source_id, entity_type, entity_id, field, value, `observed_at`, `retrieved_at`, `valid_as_of`, freshness, raw_payload_hash |
| `fixture` | id, sport, competition, season, home_id, away_id, kickoff_utc, venue, status, referee_id |
| `price_snapshot` | fixture_id, bookmaker, market_key, selection, line, decimal_odds, `captured_at`, is_opening, is_closing |
| `market_definition` | market_key, settlement rule (e.g. AH quarter-line split, DNB void), period (FT/1H/2H), extra-time rule |
| `split_snapshot` | fixture_id, provider, market_key, selection, ticket_pct, money_pct, sample_note, `captured_at` |
| `availability` | fixture_id, player_id, status (out/doubtful/suspended), lineup_status (confirmed/predicted), source_id, `observed_at` |
| `feature_snapshot` | fixture_id, `as_of`, feature_set_version, values (JSON), input observation ids |
| `prediction` (ledger) | id, fixture_id, model_id, model_version, family (independent/market_informed), market_key, selection, line, probability, interval, `created_at`, input_hash, record_hash, prev_hash |
| `settlement` | fixture_id, market_key, selection, line, result (win/lose/push/half-win/half-loss/void), source_id |
| `run_log` | run_id, started_at, agents run, warnings, abstentions |

The ledger is hash-chained (`record_hash = sha256(prev_hash + record)`) and only ever inserted into. A database trigger blocks updates and deletes. Corrections go in as new rows that reference the original.

## 5. Market normalisation

- A canonical `market_key` grammar: `{period}:{market}:{line}`, e.g. `FT:1X2`, `FT:AH:-0.75`, `1H:TOTAL:1.5`, `FT:TEAM_TOTAL:HOME:1.5`, `FT:CORNERS:TOTAL:9.5`, `FT:PLAYER_SOT:<player_id>:0.5`.
- Per-bookmaker mapping tables translate provider names into canonical keys, including settlement differences (e.g. whether corners include extra time, how player props treat non-starters).
- Asian lines are settled with explicit split-stake rules so quarter lines give half-win and half-loss results.
- A market is **supported** only when (a) its settlement is mapped, (b) a model in the registry produces it, and (c) A8 reports adequate input coverage. Anything else returns `unsupported`, with no probability.

## 6. Modelling

**Independent family** (no market prices as inputs):
- Poisson and Dixon–Coles with time decay (score grid → 1X2, DC, DNB, AH, totals, team totals, BTTS, correct score).
- Half-specific goal models for 1H/2H markets.
- Elo ratings (goal-difference K) → probabilities via ordered logit.
- Logistic regression, XGBoost, LightGBM on `as_of` features (1X2, O/U, BTTS).
- Bayesian hierarchical goal model (partial pooling across teams and leagues) for uncertainty.
- Negative binomial / Poisson models for corners and cards; player shot models where player data exists.
- Monte Carlo over parameter posteriors (or bootstrap refits) to produce intervals.

**Market-informed family:** de-vigged prices, and a stacked model that may use them. Reported separately.

**Ensemble and calibration:** stacking on out-of-fold predictions only; calibration (Platt, isotonic or beta, chosen by sample size) fitted on folds that precede the evaluation fold.

**Derived quantities** per selection: raw implied probability, overround, margin-adjusted probability (several de-vig methods), model probability with interval, fair odds, probability difference, hypothetical expected return, CLV once closed.

## 7. Backtesting

- Chronological walk-forward: refit on everything before each test window (e.g. monthly), predict the window using only `as_of` features and the price snapshot available at the chosen decision time (e.g. T−24h), never the closing price.
- Hard assertions per fold: `max(train.kickoff) < min(test.kickoff)` and every feature input has `observed_at <= as_of`.
- Metrics: Brier, log loss, RPS, ECE with reliability curves, hypothetical flat-stake ROI with realistic availability (only prices actually captured), CLV, max drawdown, bootstrap CIs, rolling drift (PSI on features, rolling log loss).
- Baselines: de-vigged market, home-advantage-only, league base rates, plain Elo.
- Results broken down by league, market and season.

## 8. Reporting

The daily report (Markdown → HTML, archived per run) has a section per match: information, freshness table, team stats, H2H, squad and tactics, available markets, opening and current odds, implied probabilities, model probabilities with intervals, model-market disagreement notes, missing information, model track record for that league and market, and sources. Every sentence is tagged **[Fact]**, **[Estimate]** or **[Interpretation]**. A match whose checks fail shows an abstention block with reasons.

## 9. Interfaces

- **CLI:** `quant90 ingest|features|predict|backtest|report|run daily`.
- **FastAPI:** read-only endpoints for fixtures, match research, predictions, performance and source health. No write endpoints for predictions.
- **Streamlit dashboard** (dark theme): today's fixtures, match pages, odds movement, splits (only when genuine data exists), stat comparisons, probability tables, track record, calibration plots, source health, run logs. A permanent "Paper testing only" banner.

## 10. Infrastructure and security

- Python 3.12, `uv` lock file with exact pins and hashes; `pip-audit` and `ruff` in CI.
- SQLite with WAL for the MVP; SQLAlchemy and Alembic so PostgreSQL is a connection-string change.
- Secrets via environment variables and GitHub Actions secrets only; `.env` git-ignored; a secret-scanning pre-commit hook.
- Never load pickles from outside; model artefacts are content-hashed and verified on load.
- Every adapter carries a token-bucket rate limiter, caching, and a ToS flag; adapters marked `restricted` are disabled by default.
- GitHub Actions: CI on push; scheduled `run daily` with the database persisted as an artefact or external Postgres.

## 11. Proposed folder structure

```
quant90/
├── pyproject.toml / uv.lock / .env.example / NOTICE.md (third-party attributions)
├── src/quant90/
│   ├── core/          provenance, time (as_of), ledger, hashing, config
│   ├── markets/       canonical keys, bookmaker mappings, settlement, devig
│   ├── adapters/      one module per provider (+ base class, rate limiter, cache)
│   ├── storage/       SQLAlchemy models, migrations, repositories
│   ├── agents/        odds, splits, stats, news, quant, tactical, backtest, audit
│   ├── models/        poisson, dixon_coles, elo, logistic, gbm, bayes, montecarlo, ensemble, calibration
│   ├── evaluation/    metrics, walk_forward, baselines, drift, bootstrap
│   ├── reporting/     templates, report builder (fact/estimate/interpretation)
│   ├── api/           FastAPI app (read-only)
│   ├── orchestrator/  tool schemas for Claude, run plans
│   └── sports/football/   football features and markets (later: basketball, tennis)
├── dashboard/         Streamlit app
├── tests/             unit, property, leakage, golden-value, adapter-contract tests
├── docs/              these reports, methodology, data-source register
└── .github/workflows/ ci.yml, daily.yml
```

## 12. Roadmap (incremental, each step verified before the next)

| Phase | Scope | Exit criterion |
|---|---|---|
| 1 | Repo audit + architecture (this document) | Reviewed by Elias |
| 2 | Data provider comparison and cost estimate | Chosen MVP sources with confirmed terms and pricing |
| 3 | Core: provenance, storage, ledger, market keys, de-vig | Unit tests incl. hash-chain and settlement tests pass |
| 4 | First adapters: Football-Data.co.uk historical results + closing odds; one fixtures/odds API | Adapter contract tests and one recorded live pull |
| 5 | Models: Poisson, DC, Elo + baselines; walk-forward harness with leakage assertions | Historical validation report on top-5 leagues |
| 6 | Report generator + Claude orchestrator tools + read API | One end-to-end daily run on real fixtures |
| 7 | Streamlit dashboard | Dashboard preview |
| 8 | GBMs, Bayesian, calibrated ensemble; corners and cards | Each beats or matches baselines before being enabled |
| 9 | News, lineups, tactical, splits (only where licensed data exists) | Each source documented, tested, ToS-cleared |
| 10 | GitHub Actions schedule, Postgres option | Scheduled run green for a week |

## Open decisions for Elias

1. **Repository:** which GitHub repo to build in (or permission to create a new private one under your account).
2. **Budget:** monthly data budget. It decides whether odds history, injuries/lineups and betting splits come from paid APIs or stay out of scope for the MVP.
3. **MVP leagues:** suggested start is the top 5 European leagues, where free historical results and closing odds exist.
