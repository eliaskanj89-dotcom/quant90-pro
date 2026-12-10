# 10 QUANT90 GLOBAL: phase report (2026-12-10)

Research and paper-testing only. No bookmaker accounts, wagers or money. Nothing here is live.

## 1. Integrations completed

"Tested" means the source was fetched for real, normalised, stored, and checked; for hosts outside
GitHub that happened on the GitHub Actions collector (this build session cannot reach them).

| Source | Sport | Status | Evidence |
|---|---|---|---|
| Football-Data.co.uk, current season | football (top 5) | **working** on the collector | 2025/26: 1,752 fixtures; 2026/27: 657 fixtures to date; 128,115 prices |
| openfootball football.json | football (top 5) | **working** | 3,504 events: 2,001 completed, 1,097 scheduled to May 2027, 405 result_pending, 1 cancelled |
| Cross-source check openfootball vs Football-Data | football | **working** | all 2,001 completed openfootball results (2025/26 and 2026/27) matched a Football-Data fixture with **0 score mismatches**; 0 unresolved names after 36 reviewed aliases |
| nflverse schedules + lines | NFL | working (since round 2) | 7,548 games, 79 scheduled to 2027-01-10 |
| nflverse team stats (EPA) | NFL | **working** | 179,004 team-game stat rows 1999–2026 |
| Tennis Match Charting Project | tennis | **working** (charted sample only) | 6,326 matches (5,906 complete, 420 incomplete/retired), 1,061 players, 164,450 stats |
| F1DB | F1 | working | 1,172 races to 2026-12-06 |
| Jolpica F1 | F1 | **working** (results paging fixed after the first run) | all 23 races of 2026 with full classifications; 2027 calendar when published |
| Cricsheet (recent 30 days) | cricket | **working** on the collector | 304 matches 2026-11-05 to 2026-12-08 (1 abandoned) |
| Lichess broadcasts (monthly) | chess | **working** on the collector | 33,482 over-the-board games (939 without a result) |
| Retrosheet, FiveThirtyEight NBA, international results | MLB, NBA history, national teams | working (round 2) | 61,634 / 63,157 / 50,092 events |
| ClubElo | football ratings | **not working yet** | no TCP connection from GitHub's runners or from cloud sessions (connect timeout, not a rate limit); see docs/results/full-history-and-clubelo-2026-12-10.md |
| The Odds API (free tier) | odds | **waiting for key** | adapter, budget guard and storage tested on synthetic payloads; status `not_configured` |

## 2. Sports supported (definition of done, section 12)

| Sport | Real data | Persisted | Discovers events | Auto-updates | Dashboard | MCP | Tests | Coverage/freshness |
|---|---|---|---|---|---|---|---|---|
| Football (top 5 + internationals) | yes | yes | yes (2026/27 fixture lists) | yes (6–12 h) | yes | yes | yes | yes |
| NFL | yes | yes | yes | yes | yes | yes | yes | yes |
| F1 | yes | yes | yes (calendar) | yes | yes | yes | yes | yes |
| Cricket | yes | yes | results only (no fixture list source) | yes | yes | yes | yes | yes |
| Chess (OTB broadcasts) | yes | yes | results only, monthly | yes | yes | yes | yes | yes |
| Tennis | yes (charted sample) | yes | no (no licensed schedule source) | yes (daily) | yes | yes | yes | yes |
| Baseball (MLB) | historical only | yes | no | season-end only | yes | yes | yes | yes |
| Basketball (NBA) | historical only (1946–2015) | yes | no | frozen | yes | yes | yes | yes |
| Ice hockey, MMA, boxing, golf, rugby, volleyball, handball, esports | **no** | – | – | – | listed as not covered | listed | – | yes |

So the fully integrated sports are **football, NFL and F1**; cricket and chess are integrated for
results; tennis, MLB and NBA are historical research sets. The rest have no licensed free source.

## 3. Live vs delayed vs historical

* **Live:** none. No free licensed live feed was found for any sport.
* **Delayed (polled every 6–24 h):** Football-Data (about twice a week), openfootball (days to weeks),
  nflverse, Jolpica F1, Cricsheet (days), Lichess (monthly).
* **Snapshot:** The Odds API once a key is set (each poll is a dated snapshot, not a tick feed).
* **Historical:** StatsBomb, Retrosheet (after the season), FiveThirtyEight NBA (frozen 2015),
  tennis charting, F1DB history, international results.

## 4. Automation status

* `quant90 collect` runs on GitHub Actions every 6 hours (plus manual runs). Each source has its own
  minimum interval; blocked or unconfigured sources are recorded without stopping the others.
* Five runs on 2026-12-10, all succeeded. Run time about 7–9 minutes when everything is due (6 of
  those minutes were ClubElo timing out before the timeout was cut to 45 s), under 2 minutes otherwise.
* State lives in the Actions cache (148 MB); reports in the job log, job summary and a 14-day artifact.
* Design and failure handling: `docs/08-deployment-design.md`.

## 5. Tests

* 82 automated tests pass, 15 dashboard render tests are skipped in CI (they need a populated
  database) and pass locally against the research database (all 15 pages).
* CI (pytest on Python 3.13) is green on main.

## 6. Models (walk-forward, `docs/results/global-models-2026-12-10.md`)

* **NFL:** Elo + EPA beats Elo alone by a small, clear margin (log-loss −0.0014, CI [−0.0022, −0.0005]),
  but the closing moneyline is clearly better than both (+0.0225 [+0.0149, +0.0296]).
* **Tennis:** Elo is far better than 50/50; surface Elo and serve/return show no clear gain over overall
  Elo on the charted sample. No licensed tennis odds exist to compare with a market.
* **Football (MVP):** Pinnacle's closing price beats every model; paper bets lost 8–10% in the holdout.

## 7. Limitations

* No live data; scheduled polling only, and GitHub can delay scheduled runs.
* openfootball results lag (405 played matches still without a score there); the Football-Data result
  is attached alongside for all but at most 10 of them, but the two sources are never merged.
* ClubElo is unreachable from GitHub's runners so far; needs a run from another network.
* Tennis data is a non-random charted sample, non-commercial licence (CC BY-NC-SA).
* NBA current seasons, NHL and current MLB are missing: the available packages draw on ESPN/NBA/NHL/MLB
  endpoints whose terms were not cleared.
* NFL success rate needs play-by-play (not yet ingested).
* Betting splits: still missing everywhere; Sportradar quote pending.
* $0 data does not give complete worldwide real-time sports coverage.

## 8. Verified recurring cost

**$0.** GitHub Actions within the free allowance (about 30–40 minutes a day at most), Actions cache
(free, 10 GB limit), free data sources. The Odds API free tier is $0 but needs Elias's own account.

## 9. Next stage

1. Elias: select the `quant90-global` environment for new threads, add `THE_ODDS_API_KEY` as a GitHub
   Actions secret, and send the Sportradar inquiry.
2. First Odds API snapshots, then match Odds API events to fixtures and measure closing-line value
   of the models on new matches (paper only).
3. ClubElo from a network that can reach it; NFL play-by-play for success rate.
4. ~~Full Football-Data history from 1993/94, then re-run the backtest~~ done 2026-12-10: the market still wins (docs/results/full-history-and-clubelo-2026-12-10.md).
