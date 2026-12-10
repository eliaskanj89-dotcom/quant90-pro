# QUANT90 PRO: MVP phase report (2026-12-10)

Research and paper-testing only. Budget spent: €0. No subscriptions, no bookmaker accounts.

## What was implemented

| Phase | Implemented |
|---|---|
| 0. Repository | Private repo, pinned dependencies, CI (pytest on Python 3.13), Dockerfile, docker-compose, NOTICE (licences), CHANGELOG, `.env.example` with no secrets |
| 1. Core and database | Odds conversion and de-vig (proportional, power, Shin), settlement incl. Asian quarter lines, metrics, provenance envelope, 20-table schema, append-only hash-chained prediction ledger (DB triggers block UPDATE/DELETE) |
| 2. Historical data | Adapters and idempotent ingest for Football-Data.co.uk, openfootball UCL, StatsBomb open data; deterministic team-name resolution with a reviewed alias table; coverage matrix (historical vs live); source health |
| 3. Models and validation | Base rates, Elo-logit, Poisson, Dixon–Coles (own code); monthly walk-forward backtest vs de-vigged Pinnacle close and pre-match prices; log loss, Brier, RPS, ECE; cluster-bootstrap CIs; discovery/holdout; BH correction; paper bets with CLV; predictions written to the ledger |
| 4. Claude integration | MCP server (official SDK 2.3, stdio) with 13 read-only tools; every response carries sources, validation and errors |
| 5. Dashboard | Streamlit, dark theme, 9 pages: match center, teams and H2H, odds movements, model vs market, model performance, strategy lab, historical replay (labelled NOT LIVE), coverage and source health, prediction ledger |
| 6. Research and splits | Blacksmith lab moved into `research/blacksmith/` (claims DB, pre-registration, findings, tests); splits provider interface with validation; every competition-season marked `missing` |

## Data loaded (local database, not committed)

| Source | Rows |
|---|---|
| Football-Data.co.uk, top 5 leagues 2012/13–2025/26 | 25,241 fixtures, 1,162,348 price observations, match stats |
| openfootball UCL 2011/12–2025/26 | 1,997 fixtures (match counts equal the files' declared counts every season) |
| StatsBomb open data | 2,187 matches: 1,924 attached to existing fixtures, 263 new (all outside Football-Data coverage), 60,988 line-up rows |
| Betting splits | 0 observations; 106 competition-seasons marked `missing` |

Team resolution: after the alias table, 0 unresolved names for teams from covered leagues.

## What was tested

* 65 automated tests pass (odds, settlement, metrics, ledger incl. tamper detection, identity,
  adapters, ingest + coverage, models incl. parameter recovery and no-lookahead, walk-forward
  block boundaries, MCP tool envelopes, splits validation, Blacksmith lab).
* 9 dashboard page-render tests pass against the full database (skipped in CI: they need data).
* MCP server exercised over stdio with the official client: 13 tools listed, calls returned.
* Ledger: 379,908 backtest predictions appended; hash chain verified intact.

## Headline result: the market wins

Holdout 2019/20–2025/26, 11,303 matches, log loss (lower is better):
Pinnacle close 0.9691 · Pinnacle pre-match 0.9715 · Dixon–Coles 0.9914 · Elo 0.9915 ·
Poisson 0.9920 · base rates 1.0751. Every model is worse than the Pinnacle close with a 95% CI
excluding zero. Paper bets on model–market disagreements (edge ≥ 5%) lost 8–10% in the
holdout with CIs entirely below zero and negative closing-line value. Full table:
`docs/results/backtest-baselines-2026-12-10.md`.

## What failed or is blocked

* `www.football-data.co.uk` and `api.clubelo.com` are blocked by this build environment's network
  policy. The 2012/13–2025/26 files were verified byte-for-byte against the original site and
  loaded from a local cache. Seasons from 1993/94 to 2011/12 and the current 2026/27 season are
  not loaded; ClubElo ratings are not ingested.
* Repository creation through the API was refused in this session; the owner created it.
* Instagram, Telegram and Telemetr content for the Blacksmith study could not be read.
* Pinnacle closing prices stop around January 2026 in the source files, so late-2025/26 fixtures
  fall back to abstention for the market benchmark (856 of 21,589 test fixtures).

## What remains incomplete

* Fuller history: run `quant90 fetch` from a machine (or environment) that can reach
  football-data.co.uk, then `quant90 ingest`.
* StatsBomb events (xG, shots) and player-level stats are not ingested.
* Market-informed and ensemble models, bivariate Poisson, match-state models, uncertainty
  intervals for individual forecasts.
* Prefect flows, MLflow tracking, DuckDB analytics layer and PostgreSQL deployment are designed
  (docs/05) but not wired in; SQLite is used.
* No live data. Sportmonks, The Odds API and Sportradar adapters are disabled stubs, untested.
* Sportradar splits pricing has not been requested yet (needs the owner's go-ahead to contact them).
