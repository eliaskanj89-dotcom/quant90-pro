# 08 Deployment design ($0 recurring)

## What runs where

| Component | Where | Cost | Notes |
|---|---|---|---|
| Collector (`quant90 collect`) | GitHub Actions, `.github/workflows/collect.yml`, every 6 h + manual | $0 within the free allowance | private repo: 2,000 Linux minutes/month on GitHub Free; a run takes a few minutes |
| Collector state (SQLite + raw files) | Actions cache, newest `collector-*` entry | $0 (10 GB per repo) | rebuilt from sources if evicted (7 days unused) |
| Run reports | Actions artifact `collector-report-<run>` (14 days) + job summary table | $0 | `collect.json`, `monitor.json` |
| Tests | GitHub Actions `ci.yml` on every push | $0 | |
| Research database, backtests, dashboard, MCP | Elias's computer (or any always-on machine) | $0 | `streamlit run dashboard/app.py`, `quant90 mcp` |
| Always-on alternative to Actions | `quant90 collect --loop --interval 900` on a home machine | electricity only | sources still obey their minimum intervals |

The collector needs no Claude API calls. Claude only reads the database through the MCP server.

## Polling, not real time

GitHub starts scheduled jobs on a best-effort basis (often minutes late, occasionally skipped under
load). The system therefore claims **scheduled polling every ~6 hours**, never continuous monitoring.
Each source has its own minimum interval (`min_interval_minutes`, shown on the Automation Control
Center page): e.g. openfootball 6 h, nflverse 12 h, ClubElo and Cricsheet 24 h, Retrosheet 7 days.

## Provider limits

| Source | Published limit | QUANT90 behaviour |
|---|---|---|
| Jolpica F1 | 4 req/s, 500 req/h | 3 requests per run, at most every 6 h |
| The Odds API (free) | 500 credits/month | 6 credits per poll (h2h, eu, 6 competitions), at most every 12 h = about 360/month; stops when `x-requests-remaining` < 50 |
| ClubElo, Football-Data, Cricsheet, Lichess | no published numeric limit | one file per resource, at most daily (Football-Data 12 h) |
| GitHub-hosted files | GitHub fair use | conditional on interval; checksummed |

Permanent HTTP errors (401/403/404/410) are not retried; transient errors retry 3 times with backoff.

## Failure handling

* Each source runs in isolation. `blocked` (network refused) and `not_configured` (missing key) are
  recorded in `ingest_run`; the job still succeeds and the other sources continue.
* A parsing failure rolls back that source only, records `failed`, and makes the job exit non-zero, so
  GitHub emails the repository owner. Stored data is never overwritten by a failed run.
* Status/score changes are applied and written to `reconciliation_log`; first-published lines and stats
  are never overwritten (a different later value is logged instead).
* `quant90 monitor` and the Automation Control Center flag sources whose last success is older than
  their expected cadence (`stale`) or that keep failing.

## Secrets

`THE_ODDS_API_KEY` is read from the environment only: GitHub repository secret for the collector, cloud
environment secret for Claude sessions, local `.env` (git-ignored) on a computer. It is never logged
(error messages omit the request URL).

## Known operational limits

* GitHub disables scheduled workflows in **public** repositories after 60 days without activity. The
  repository is private, so this does not apply today; re-enable from the Actions tab if it ever does.
* The Actions cache holds the collector's own database, not the 1.2 GB research database with the
  prediction ledger and 6 GB of StatsBomb events; those stay on the research machine.
