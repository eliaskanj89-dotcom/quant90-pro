# QUANT90 GLOBAL (formerly QUANT90 PRO)

Multi-sport probability research and paper-testing platform.

> **Research and paper-testing only.** QUANT90 does not connect to bookmaker accounts, place
> wagers, handle deposits or move money. Nothing it produces is a promise of profit. Model output
> is compared against margin-adjusted bookmaker probabilities, and when the market is more
> accurate the reports say so.

## Status

MVP under construction. See [CHANGELOG.md](CHANGELOG.md) for what is implemented and tested.

| Area | State |
|---|---|
| Database schema (fixtures, prices, splits, ledger) | implemented, tested |
| Historical ingest: Football-Data.co.uk, openfootball UCL, StatsBomb open data | implemented, tested |
| Coverage matrix and source health | implemented, tested |
| Baseline models + walk-forward backtest vs Pinnacle | implemented, tested. **The market beats every baseline.** |
| MCP server for Claude (23 read-only tools) | implemented, tested |
| Streamlit dashboard (15 pages incl. Global Event Center, Automation Control Center, Coverage Matrix) | implemented, render-tested |
| Blacksmith claims lab (`research/blacksmith`) | moved in, tests pass |
| StatsBomb events: shots and xG per team and player (2,187 matches) | implemented, tested |
| Stacked models: calibrated Dixon–Coles, independent ensemble, market blend | implemented; market still more accurate |
| Multi-sport layer: NFL (incl. current season and lines), F1, MLB, NBA history, international football | implemented, tested |
| `sync` (with retries, isolation, optional loop), result reconciliation log, provider monitor | implemented, tested |
| Dashboard: multi-sport terminal and provider monitor pages | implemented, render-tested |
| GLOBAL sources: 2026/27 top-5 fixtures, tennis charting, NFL EPA (tested here); ClubElo, Football-Data current, Jolpica F1, Cricsheet, Lichess, The Odds API (run on GitHub Actions) | see docs/10 |
| Scheduled collector (`quant90 collect`, GitHub Actions every 6 h) | implemented, running |
| Live data | **none**. Everything is historical, delayed or a dated snapshot. |
| Betting splits | schema and interface only; every value is explicitly `missing` |

## Quick start

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,dashboard,mcp]"
cp .env.example .env            # no keys are needed for the €0 MVP
quant90 init-db
quant90 fetch                   # downloads raw data from the original sources
quant90 ingest
quant90 coverage                # what data exists, per competition and data type
quant90 health --offline
quant90 sync                    # NFL, F1, MLB, NBA history, international football (free, licensed)
quant90 sync --loop --interval 3600   # keep refreshing; each source isolated, failures logged
quant90 monitor                 # freshness vs expected cadence, failures, reconciliation issues
quant90 backtest                # walk-forward vs Pinnacle; writes to the prediction ledger
quant90 report --out reports/latest.md
quant90 verify-ledger
streamlit run dashboard/app.py  # or: docker compose up dashboard
pytest
```

## Claude (MCP)

`.mcp.json` registers the server for Claude Code; elsewhere use `claude mcp add quant90 -- quant90 mcp`.
Tools: search_teams, get_fixtures, get_match, get_h2h, get_team_stats, get_player_lineups,
get_market_observations, run_model, evaluate_hypothesis, generate_report, get_coverage,
check_source_health, get_prediction_history. Each returns data with its sources, validation
and errors, so answers can cite tool output instead of inventing numbers.

## Layout

```
src/quant90/
  core/        odds conversion and de-vig, settlement, metrics, provenance, hash-chained ledger
  storage/     SQLAlchemy schema (SQLite default, PostgreSQL via QUANT90_DB_URL)
  identity/    deterministic team-name resolution (config/team_aliases.csv)
  adapters/    one adapter per source; paid providers are disabled until approved
  ingest/      idempotent historical ingest with per-run logs
  models/      base rates, Elo, Poisson, Dixon-Coles
  backtest/    walk-forward engine
  reporting/   coverage matrix, source health, markdown reports
  mcp_server/  MCP tools and server
dashboard/     Streamlit app
research/      Blacksmith claims lab
config/        team aliases
docs/          architecture, repository audit, data-provider feasibility
tests/         pytest suite
```

## Data rules

* Every observation stores its source. Prices store their phase (`pre_match_snapshot` or
  `closing`); Football-Data.co.uk gives no capture time, so `captured_at` is NULL with a note.
* Incomplete price sets are skipped, never filled. Missing statistics stay NULL.
* Betting splits are only stored from a licensed provider. None is configured, so
  `splits_coverage` marks every competition-season as `missing`.
* Historical availability is never presented as live availability.
* Raw third-party data is not committed. See [NOTICE.md](NOTICE.md) for licences and attribution.

## Configuration

Environment variables (see `.env.example`): `QUANT90_DB_URL`, `QUANT90_DATA_DIR`, and the API keys
for future paid providers. A paid adapter only runs when its key is set **and**
`QUANT90_ALLOW_PAID_PROVIDERS=1` is set by the owner.
