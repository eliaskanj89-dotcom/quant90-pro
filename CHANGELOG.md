# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow SemVer.

## [Unreleased]

### Added (full football history, 2026-12-10)
- Football-Data.co.uk top 5 leagues 1993/94-2011/12 loaded (with 2012/13-2026/27: 170 files,
  59,736 fixtures, 1.51M price rows); per-season validation; 3 reviewed team aliases
  (Villareal, Dusseldorf, Leipzig = VfB Leipzig).
- Walk-forward re-run vs Pinnacle: replication (run 2fb7967c) and full-history training (run
  03c87f35). Pinnacle close still beats every model; full history does not help (Elo slightly
  worse). docs/results/full-history-and-clubelo-2026-12-10.md, pre-registration alongside.

### Fixed
- Football-Data parser silently dropped 868 rows with empty trailing cells (2002/03-2004/05 files);
  rows are now trimmed, and a row with data beyond the header is rejected instead of skipped.
- ClubElo collector: ratings fetched before fixtures, stops at the first failure and labels it
  (network_unreachable / rate_limited / forbidden / provider_error). Diagnosis: api.clubelo.com never
  completes a TCP connection from cloud networks (GitHub runners, the build session); not a rate limit.

### Added (QUANT90 GLOBAL)
- Universal event schema: period scores, team/athlete statistics, athletes, append-only
  multi-bookmaker price snapshots; statuses scheduled, result_pending, postponed, cancelled,
  abandoned, incomplete; reschedules and status changes logged.
- Sources: openfootball 2025/26-2026/27 top-5 fixtures, Tennis Match Charting Project, nflverse
  team EPA, ClubElo, Football-Data current season, Jolpica F1, Cricsheet, Lichess broadcasts,
  The Odds API free tier (key-gated, credit budget).
- `quant90 collect` (per-source minimum interval, isolation, retries, `--loop`) and a GitHub
  Actions schedule every 6 hours with cached state (`.github/workflows/collect.yml`).
- Cross-source check openfootball vs Football-Data 2025/26: 1,751 matched, 0 score mismatches;
  36 reviewed team aliases added.
- Models: NFL Elo + EPA, tennis surface Elo + serve/return (docs/results/global-models-2026-12-10.md).
- MCP: `events_on_date`, `upcoming_fixtures`, `compare_competitors`, `sport_event_detail`,
  `run_sport_model`, `daily_report`.
- Dashboard: Global Event Center, Event Intelligence, Statistical Research, Automation Control
  Center, Coverage Matrix; Market Analysis shows Odds API snapshots when present.
- Docs: 08 deployment design, 09 repository audit, 10 GLOBAL report.

### Added (round 2)
- StatsBomb event ingestion: shots, shots on target, goals and StatsBomb xG per team and player
  for all 2,187 open-data matches (shoot-outs excluded); event files verified against git blob hashes.
- Cross-source result check: StatsBomb scores compared with stored fixtures (0 mismatches found).
- Stacked second-stage models fitted only on earlier out-of-sample months: `dc_calibrated`,
  `ensemble_indep`, `blend_market`. Backtest now also compares with the Pinnacle pre-match price.
- Multi-sport schema (`sport_event`, results, lines, third-party forecasts, `reconciliation_log`)
  and adapters for nflverse, F1DB, Retrosheet, FiveThirtyEight NBA and international results.
- Idempotent multi-sport ingest: corrections are logged; first published line kept; upcoming
  NFL lines stored as dated snapshots.
- `quant90 sync` (retry with backoff, per-source isolation, `--loop`) and `quant90 monitor`.
- Cross-sport validation (`evaluate_hypothesis`): NFL Elo vs closing line, NBA Elo vs 538, MLB Elo.
- MCP tools: `sports_overview`, `get_sport_events`, `get_sport_event`, `get_provider_status`.
- Dashboard pages: Multi-sport terminal, Provider monitor.
- Docs: `docs/07-free-data-sources.md`, results in `docs/results/`.

### Added
- Project scaffold: pinned dependencies, src layout, CI (pytest on Python 3.13), Dockerfile and
  docker-compose, NOTICE with data licences, `.env.example` without secrets.
- `core`: odds conversion (decimal, fractional, American), overround, de-vig (proportional,
  power, Shin), settlement (1X2, DNB, double chance, BTTS, totals and Asian handicap with quarter
  lines), scoring metrics (log loss, Brier, RPS, ECE, cluster bootstrap, max drawdown),
  provenance envelope, append-only hash-chained prediction ledger.
- `storage`: schema for competitions, seasons, teams, provider id map, fixtures, team and player
  stats, line-ups, bookmakers, price observations, split observations, splits coverage, ratings,
  predictions, backtest runs and ingest runs. UPDATE and DELETE on the ledger are blocked by
  database triggers (SQLite and PostgreSQL).
- Adapters: Football-Data.co.uk (checksummed CSVs), openfootball Champions League (CC0 text
  parser incl. extra time and penalties), StatsBomb open data (matches, line-ups). Disabled
  stubs for ClubElo, Sportmonks, The Odds API and Sportradar splits.
- Ingest pipeline: idempotent, logged per run, deterministic team resolution with an alias table.
- Coverage matrix (competition × season × data type, historical vs live) and source health.
- CLI: `init-db`, `fetch`, `ingest`, `coverage`, `health`, `verify-ledger`.
- Docs: repository evaluation, architecture, PRO repository audit, data-provider feasibility.

- Models (independent, no bookmaker input): base rates, Elo with a multinomial logistic mapping,
  Poisson and Dixon–Coles (own implementation, analytic gradient, time decay, abstains on teams
  with fewer than 5 matches in the window).
- Walk-forward backtest: monthly refits, leakage assertion per block, Pinnacle closing and
  pre-match benchmarks (power de-vig), log loss / Brier / RPS / ECE, cluster-bootstrap CIs,
  discovery vs holdout periods, flat-stake paper bets with CLV, Benjamini–Hochberg correction.
  Predictions are appended to the hash-chained ledger in `backtest_replay` mode.
- Markdown report separating facts and interpretation. CLI: `backtest`, `report`.
- First baseline result (docs/results): the Pinnacle closing line beats every baseline model in
  both periods; paper bets on model–market disagreements lost money with CIs below zero.

- MCP server (official SDK 2.3, stdio) with 13 read-only tools returning provenance envelopes.
- Streamlit dashboard with nine pages, including a historical replay labelled NOT LIVE.
- Betting-splits provider interface with validation; coverage flips from `missing` only when
  real observations are stored.
- Blacksmith claims lab under `research/blacksmith` (raw data git-ignored).
- MVP phase report: `docs/06-mvp-phase-report.md`.

### Known limitations
- football-data.co.uk and api.clubelo.com are blocked by the build environment's network
  policy; the 2012/13–2025/26 Football-Data files were verified byte-for-byte against the
  original site and loaded from a local cache. Seasons 1993/94-2011/12 and 2026/27 were
  loaded on 2026-12-10 once the hosts were allowed.
- Pinnacle closing prices in Football-Data.co.uk stop around January 2026.
- StatsBomb event data (xG) is not ingested yet.

## Commercial website and membership
- FastAPI API, auth, server-side VIP gating, admin publication workflow, append-only published record and settlement.
- React/TypeScript web app: public site, member dashboard, admin workspace.
- Stripe test-mode handlers (inactive). Docs 11 (data rights and legal) and 12 (install, deploy, tests, costs, limitations).

## Competitor benchmark and event centre
- Event centre (grouped scoreboard, day stepper, sport/competition/team filters), event pages (summary, form, head-to-head, market, forecast), team pages, public model-versus-market page with data-quality warning.
- Docs 13: competitor feature matrix with source links, what was adopted, remaining gaps.

## Pre-launch readiness (2026-12-10)
- Prospective forecast archive (append-only, hash-chained) + collector step; /forecast-archive page.
- Windows preview scripts (untested on Windows) and docs/14.
- Market-efficiency analysis and research methodology (docs/15).
- Draft permission requests (docs/16, NOT SENT), payments/Lebanon (docs/17), lawyer checklist (docs/18).

## Product scope correction (2026-12-10)
- Customer site reduced to five sections (docs/19); research tools moved behind admin.
- Units per entry, richer settlement states, manual-review queue, period/sport/kind performance, new tests.
