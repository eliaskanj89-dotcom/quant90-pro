# QUANT90 PRO: System Architecture

**Draft v0.2, 9 Dec 2026.** This supersedes [02-system-architecture-v0.1.md](02-system-architecture-v0.1.md), which covered the original QUANT90 brief. Research and paper-testing mode only: no bookmaker accounts, no wagers, no deposits, no real-money automation.

## 1. Design principles

1. **Python computes, Claude orchestrates.** All numbers come from deterministic, tested Python. Claude plans work, calls typed MCP tools, reads structured results and writes narrative. No MCP tool lets Claude write a probability or edit the ledger.
2. **Provenance on every value.** Source, provider record ID, `observed_at` (when the fact happened), `retrieved_at` (when we fetched it), `valid_as_of`, freshness status and licence tag.
3. **Event-sourced and point-in-time.** Raw provider payloads are stored immutably and current state is a projection, so any historical moment can be rebuilt with `as_of`.
4. **Independent and market-informed models stay separate**, stored and reported side by side.
5. **Abstain when inputs are unreliable.** A failed audit blocks the numerical forecast, and the report says why.
6. **No arbitrary confidence scores.** Uncertainty is shown only as statistical intervals and documented sample sizes.
7. **Never substitute.** When a provider fails, the value is `missing` with the error. It is never replaced by a cached value shown as current, or by a simulated value. Demo data is flagged in the database (`is_demo`) and in every UI element.
8. **Sport-agnostic core**, with football as a plug-in.

## 2. Layers

```
 Claude (orchestrator) ── QUANT90 skills (SKILL.md playbooks)
        │  MCP (stdio, typed tools, JSON with sources/timestamps/validation/errors)
 ┌──────▼──────────────────────────────────────────────────────────────┐
 │ MCP server (modelcontextprotocol/python-sdk): read + run tools      │
 └──────┬──────────────────────────────────────────────────────────────┘
 ┌──────▼──────────────────────────────────────────────────────────────┐
 │ Agent services (15 Python packages with Pydantic I/O)               │
 └──────┬──────────────────────────────────────────────────────────────┘
 ┌──────▼──────────────────────────────────────────────────────────────┐
 │ Domain core: entity resolution · market normaliser · odds maths ·   │
 │ feature builder (as_of) · model registry · metrics · ledger         │
 └──────┬──────────────────────────────────────────────────────────────┘
 ┌──────▼──────────────────────────────────────────────────────────────┐
 │ Storage: PostgreSQL (system of record) · Parquet + DuckDB           │
 │ (analytics/backtests) · MLflow (experiments, model registry)        │
 └──────┬──────────────────────────────────────────────────────────────┘
 ┌──────▼──────────────────────────────────────────────────────────────┐
 │ Adapters (one per provider): rate limiter, retries, cache, pandera  │
 │ schema check, raw payload archive, ToS flag                         │
 └─────────────────────────────────────────────────────────────────────┘
 Scheduling: Prefect flows   Surfaces: Streamlit dashboard, FastAPI (read-only), reports
 Packaging: Docker Compose (app, postgres, prefect, mlflow, dashboard)
```

SQLite stays available for a single-user local install. SQLAlchemy and Alembic keep both databases working.

## 3. The 15 agents

| # | Agent | Responsibility | Key outputs |
|---|---|---|---|
| 1 | **Live match tracker** | Polls live providers within rate limits and applies events to the match state machine | Event log, live state, clock, stoppage time |
| 2 | **Historical statistics** | Loads and maintains the historical database | Team, match and season stats; home/away splits; last 5/10/20 |
| 3 | **Head-to-head research** | H2H queries with a venue cut, era weighting and sample-size notes | H2H records with *n* and date range |
| 4 | **Odds & market intelligence** | Price snapshots, odds-format normalisation, opening/intermediate/closing prices, de-vig, movement | Normalised price series, overround, fair probabilities |
| 5 | **Betting splits research** | Licensed splits only; studies splits vs line moves vs results | Splits series, or `unavailable` |
| 6 | **Tactical analysis** | Formations and style metrics from event data (kloppy/socceraction) | Style vectors, formation matchups, coverage flags |
| 7 | **Player performance** | Player stats, minutes, per-90 rates with shrinkage | Player profiles with sample sizes |
| 8 | **Injuries & lineup verification** | Availability with status `confirmed`, `predicted` or `reported`; cross-source checks | Availability table, lineup diffs |
| 9 | **Quantitative modelling** | Runs the model registry for supported markets | Probabilities, intervals and fair odds for each model family |
| 10 | **Statistical strategy research** | Turns documented strategies into falsifiable hypotheses and tests them | Hypothesis registry entries with results |
| 11 | **Backtesting laboratory** | Historical replay with `as_of` data; walk-forward | Metric tables, CIs, drawdowns, experiment log |
| 12 | **News verification** | Collects attributed news, matches claims to entities, flags single-source claims | News items with corroboration status |
| 13 | **Data quality auditing** | Freshness, conflicts, identity and schema checks; abstain decisions | Audit report per match; veto |
| 14 | **Independent model critic** | Challenges model outputs: calibration drift, leakage tests, sensitivity, signs of overfitting | Critique with pass/warn/fail |
| 15 | **Consolidated reporting** | Assembles the report from audited outputs and tags each statement Fact, Estimate or Interpretation | Report (Markdown/HTML) with sources |

Agents 13 and 14 must pass before agent 15 can publish. Agent 14 works only from stored artefacts (ledger, backtests, feature snapshots), so its check is independent of the code path that produced the forecast.

## 4. Live football intelligence

**Match state machine:** `scheduled → (delayed) → live:1H → halftime → live:2H → (extra time) → (penalties) → completed`. It also has `suspended`, `postponed`, `abandoned`, `cancelled` and `awarded`. Every transition is an event with a source and timestamp.

**Data freshness status** is tracked separately from match status:
- `live`: updated within the expected poll interval.
- `delayed`: provider lag is beyond the threshold.
- `stale`: no update beyond a hard threshold.
- `unknown`.

**Event handling:**
- Each provider event is stored raw with a deterministic dedupe key. The key is (provider, provider_event_id) or, when there is no ID, a hash of type, minute, team and player.
- **Corrections** are new events that supersede earlier ones, never edits. An example is a goal reassigned or disallowed after VAR. The projection shows the latest state and the timeline can show the history.
- **Provider disagreement:** when two sources differ on the score or a key event, the state is marked `conflict`. It stays that way until the sources agree or a configured primary source settles it.
- VAR decisions, penalties, cards, subs, possession, shots, xG, corners and fouls are captured only where the provider supplies them. Missing fields are shown as missing.

**Rate limits:** a token bucket per provider. The poll interval adapts to the number of live matches so the daily quota isn't exceeded. The dashboard shows the remaining budget.

## 5. Historical database (core tables)

| Area | Tables |
|---|---|
| Identity | `team`, `competition`, `season`, `player`, `referee`, `venue`, `provider_id_map(entity_type, internal_id, provider, provider_id, confidence, verified_by)` |
| Fixtures | `fixture`, `fixture_status_event`, `match_event` (raw + superseded_by), `lineup`, `formation`, `team_match_stats`, `player_match_stats` |
| Availability | `availability(player, status, lineup_status, source, observed_at)` |
| Ratings | `team_rating(model, as_of, value, sd)` |
| Market | `bookmaker`, `market_definition(market_key, settlement rules, period, void/push rules)`, `price_observation(fixture, bookmaker, market_key, selection, line, odds_decimal, odds_raw, odds_format, captured_at, source_ts, phase: opening/intermediate/closing, in_play)`, `missing_price` |
| Splits | `split_observation(provider, market_key, selection, ticket_pct, money_pct, sample_note, captured_at)` |
| Research | `feature_snapshot`, `prediction` (hash-chained ledger), `settlement`, `hypothesis`, `experiment`, `audit_result`, `source_health`, `run_log` |

**Entity resolution:** every entity gets a stable internal UUID, and provider IDs map to it through `provider_id_map`. Deterministic rules (names, aliases, country, season) propose new mappings. A mapping needs either a high-confidence rule or manual verification. An ambiguous match blocks ingestion of that record rather than guessing.

**Odds formats:** decimal, fractional and American odds are converted to decimal with exact rational arithmetic. The raw string and its format are kept.

**Ledger:** append-only and hash-chained (`record_hash = sha256(prev_hash + record)`). Database triggers block updates and deletes. A correction is a new row that references the original.

## 6. Market analytics

- A canonical `market_key` grammar, e.g. `FT:1X2`, `FT:AH:-0.75`, `1H:TOTAL:1.5`, `FT:CORNERS:TOTAL:9.5` or `FT:PLAYER_SOT:<id>:0.5`, with a mapping table per bookmaker.
- A settlement engine with explicit push, void, half-win and half-loss handling, covering Asian quarter lines, draw no bet and player non-participation rules.
- Opening is the first observed price. Closing is the last pre-kick-off price, flagged if its gap to kick-off exceeds a threshold. Intermediate snapshots are kept.
- Derived values per selection:
  - raw implied probability and overround;
  - de-vigged probabilities by proportional, power and Shin methods, with the method recorded;
  - the model-market difference and its historical distribution.
- A market is shown as **available** only if a price was actually observed within the freshness window. Otherwise it shows `missing` with the last-seen time.

## 7. Statistical models

**Independent family:**
- Independent Poisson, Dixon–Coles with time decay, and bivariate Poisson.
- Elo (goal-difference K) with an ordered-logit mapping.
- A Bayesian hierarchical goal model.
- Logistic regression, XGBoost and LightGBM.
- Monte Carlo over parameter uncertainty.
- Time-dependent match-state models for in-play: remaining-time Poisson intensities conditioned on score, red cards and minute.

**Market-informed family:** de-vigged prices and models that use them, stored separately.

**Calibration and evaluation:**
- Stacking uses out-of-fold predictions, and calibrators are fitted only on earlier folds.
- Reliability is reported by league, season, market and probability bin.
- Intervals come from the posterior or from the bootstrap.
- Every model is compared with baselines (base rates, plain Elo) and with de-vigged closing prices. A model is enabled for reports only if it meets a pre-set criterion against those baselines.

## 8. Strategy research framework

This applies to any publicly documented methodology, including Blacksmith / Be Potter once you give me the correct account and source material.

1. **Source capture:** archive the source with its URL, date and hash.
2. **Claim extraction:** list each claim verbatim, keeping the stated methodology separate from our interpretation.
3. **Hypothesis registration:** turn each claim into a falsifiable hypothesis. Write its test, data window and success criterion *before* the test runs.
4. **Evidence review:** sample size, selection bias, survivorship bias, omitted losses, cherry-picked windows, and whether the quoted prices were actually available and when.
5. **Testing:** out-of-sample only, with realistic price availability. Benjamini–Hochberg controls multiple testing across each hypothesis family, and strategy searches use deflated metrics.
6. **Outcome:** supported, not supported, or untestable with the available data. Failed hypotheses stay in the log.

Screenshots are recorded as claims, never as evidence of profitability.

## 9. Backtesting laboratory

- **Historical replay:** at each decision time, the feature builder and price lookup see only rows with `observed_at <= as_of`.
- **Splits:** chronological train / validation / test periods plus rolling walk-forward. Each fold asserts `max(train.kickoff) < min(test.kickoff)`.
- **Metrics:** Brier, log loss, RPS, ECE and reliability curves, hypothetical flat-stake returns using only prices actually observed, max drawdown, bootstrap CIs, CLV and drift.
- **Tracking:** every run is an MLflow experiment with its config, data snapshot hash and code version. Failed and abandoned experiments stay in the research log.
- **Overfitting controls:** Optuna hyperparameter search runs only inside training folds. A locked final test period is touched once per model version. Comparisons across variants are corrected for multiple testing.

## 10. Independent audit before publishing

A match's report section is published only if all of these checks pass:
- Teams and competition resolve to internal IDs.
- Fixture and kick-off time match a second source.
- Player identities are resolved.
- Data is within freshness thresholds.
- Market definitions are consistent across bookmakers.
- Probabilities are valid: each in [0,1], and each market's sum is 1 within tolerance.
- The model version is recorded.
- Missing data is listed.
- Uncertainty is present.
- Sources are attributed.

If a critical check fails, the section shows an abstention block instead of numbers.

## 11. MCP server and Claude skills

The local MCP server (stdio) is built on the official Python SDK. Every tool returns:

```json
{ "data": ..., "sources": [{"provider": "...", "retrieved_at": "...", "observed_at": "..."}],
  "validation": {"status": "ok|warn|fail", "checks": [...]},
  "errors": [...], "generated_at": "...", "is_demo": false }
```

Tools: `get_fixtures`, `get_live_match_state`, `get_historical_matches`, `get_team_stats`, `get_player_stats`, `get_h2h`, `get_lineups`, `get_market_observations`, `run_model`, `evaluate_hypothesis`, `generate_report`, `check_source_health`. All inputs are validated with Pydantic. Run tools write to the ledger through the domain core, never directly.

Claude skills are SKILL.md playbooks in the anthropics/skills format: daily research run, match deep-dive, strategy claim review, backtest review and data incident triage.

## 12. Automation

Prefect flows: `refresh_fixtures`, `poll_live` (adaptive), `capture_odds`, `reconcile_completed`, `settle_and_score`, `rebuild_features`, `retrain_models` (scheduled and gated) and `daily_report`. Each flow has retries with backoff, caching and idempotent writes. A failure shows up in source health. There are no silent fallbacks.

## 13. Dashboard (Streamlit, dark theme)

Pages:
- Live scores
- Match centre: timeline, lineups, formations, stats, probability evolution
- H2H
- Team comparison
- Player comparison
- Odds history
- Betting splits (shows "no licensed source" until one is configured)
- Model comparison
- Strategy research
- Prediction ledger
- Calibration
- Data-source health
- System logs

There are global filters for date, league, team and market. A "Research and paper-testing only" banner is always shown, and anything with `is_demo = true` carries a "DEMO DATA" watermark.

## 14. Security and reproducibility

- Python 3.12 and a `uv` lock file with hashes. CI runs `pip-audit`, `ruff`, `mypy` and the tests.
- Secrets live only in environment variables or Docker secrets. `.env` is git-ignored, and secret scanning runs in pre-commit and CI.
- No pickles are loaded from outside. Model artefacts are hash-verified through the MLflow registry.
- Docker Compose runs the full stack with a one-command local start.

## 15. Folder structure

```
quant90/
├── pyproject.toml · uv.lock · docker-compose.yml · Dockerfile · .env.example · NOTICE.md
├── src/quant90/
│   ├── core/          provenance, time/as_of, ids, hashing, config, errors
│   ├── identity/      entity resolution, provider id maps
│   ├── markets/       market keys, odds formats, settlement, devig
│   ├── adapters/      football_data_uk, odds_api, sportmonks, api_football, statsbomb, open_meteo, ...
│   ├── storage/       SQLAlchemy models, Alembic migrations, DuckDB/Parquet layer
│   ├── live/          state machine, event store, reconciliation
│   ├── agents/        one package per agent (15)
│   ├── models/        poisson, dixon_coles, bivariate, elo, bayes, logistic, gbm, montecarlo, inplay, ensemble, calibration
│   ├── evaluation/    metrics, walk_forward, baselines, drift, bootstrap, multiple_testing
│   ├── research/      hypothesis registry, claim extraction templates
│   ├── reporting/     templates, report builder
│   ├── mcp_server/    tool definitions
│   ├── flows/         Prefect flows
│   ├── api/           FastAPI (read-only)
│   └── sports/football/
├── skills/            Claude SKILL.md playbooks
├── dashboard/         Streamlit app
├── tests/             unit, property, leakage, settlement, adapter-contract, golden-value, MCP contract
└── docs/
```

## 16. Build order (one verified component at a time)

| Step | Component | Exit criterion |
|---|---|---|
| 1 | Audit, feasibility and architecture (these documents) | Your review |
| 2 | Repo scaffold, Docker, CI, core provenance, ledger, odds formats, settlement, de-vig | Unit tests pass, including hash-chain and settlement edge cases |
| 3 | Database schema and entity resolution | Migrations run on Postgres and SQLite |
| 4 | Football-Data.co.uk adapter and historical load for the top 5 leagues | Record counts reconcile against the source files |
| 5 | Baselines, Elo, Poisson, Dixon–Coles and the walk-forward lab | Historical validation report against de-vigged closing odds |
| 6 | MCP server (read tools first) and first skills | MCP contract tests pass; Claude can run a historical query end to end |
| 7 | Dashboard v1 on historical data | Dashboard preview |
| 8 | Paid live and odds adapters (after you choose providers) and the live tracker | A recorded live session with reconciliation checks |
| 9 | Bivariate, Bayesian, GBMs, in-play models, ensemble; strategy research module | Each model passes its gate before being enabled |
| 10 | Prefect scheduling, daily report, model critic | A week of green scheduled runs |
