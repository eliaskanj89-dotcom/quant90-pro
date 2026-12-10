# Free data sources: discovery and licence review (2026-12-10)

Rule applied: a source is used only if its publisher grants a licence or explicit permission,
it is reached through the publisher's own distribution channel (no scraping of internal
endpoints, no access-control bypass), and its files can be checksummed. Repositories without a
licence are treated as ideas only.

## Integrated

| Sport | Source | Licence | Coverage loaded | Freshness |
|---|---|---|---|---|
| Football (club) | Football-Data.co.uk | free with credit | top 5, 2012/13–2025/26 (full history pending network) | weekly files |
| Football (club) | openfootball/champions-league | CC0 | UCL 2011/12–2025/26 | community |
| Football (club) | StatsBomb open data | research-only agreement | 2,187 matches with line-ups, shots and xG | static releases |
| Football (international) | martj42/international_results | CC0 | 50,092 matches 1872–Nov 2026 | maintainer updates |
| NFL | nflverse schedules | CC BY 4.0 | 7,548 games 1999–Jan 2027 incl. 79 scheduled; closing moneyline/spread/total; dated pre-game line snapshots | refreshed daily by nflverse |
| Formula 1 | F1DB | CC BY 4.0 | 1,172 races 1950–Dec 2026, 27,702 classifications | after race weekends |
| MLB | Retrosheet game logs | Retrosheet notice | 61,634 games 2000–2025 | season-end |
| NBA | FiveThirtyEight nba-elo | CC BY 4.0 | 63,157 games 1946–2015 + 538 Elo forecasts | frozen |

## Checked and not used

| Candidate | Reason |
|---|---|
| JeffSackmann tennis_atp / tennis_wta | No longer reachable on GitHub from this environment |
| Tennismylife TML-Database | No licence; partly collected from the ATP website |
| nflverse/nfldata | No licence file (nflverse-data release used instead) |
| NHL: hockey.db schemas, assorted repos | Schema only or no licence |
| Cricsheet | ODbL, suitable, but cricsheet.org is not reachable from this build environment yet |
| MMA (UFC stats sites) | Only scrapers of sites without permission |
| Free live-score libraries | Scrape internal endpoints (see docs/03) |

## Free odds feeds

* nflverse publishes NFL closing lines and current lines for upcoming games under CC BY 4.0.
  QUANT90 stores upcoming-game lines with a dated `snapshot_YYYY-MM-DD` phase, so repeated syncs
  build a daily line history; the line at kick-off is stored as `closing` once the game is final.
* Football-Data.co.uk prices (pre-match snapshot and closing) for club football.
* The Odds API has a free tier (500 credits a month) but needs an account and key: not set up,
  needs the owner's sign-up.

## Live vs delayed vs historical

No source above is a live feed. Completed events are `historical`; upcoming events are
`scheduled_not_live` and carry the time the file was retrieved.
