# Third-party data and attribution

QUANT90 PRO does not redistribute any third-party data. Raw files live in `data/` on the machine
that runs the platform, and `data/` is excluded from version control.

| Source | Use in QUANT90 | Terms we follow |
|---|---|---|
| **Football-Data.co.uk** (https://www.football-data.co.uk) | Historical results, match statistics, bookmaker prices (pre-match snapshot and closing) | Free to use with attribution. Files are fetched from the original site, checksummed (SHA-256) in `MANIFEST.csv`, and never committed. |
| **StatsBomb Open Data** (https://github.com/statsbomb/open-data) | Matches and confirmed line-ups for the competitions StatsBomb published | Research use only under the StatsBomb Public Data User Agreement. No redistribution, no commercial use. Any publication using this data must credit StatsBomb and show the StatsBomb logo. Users are asked to register at statsbomb.com/resource-centre. |
| **openfootball/champions-league** (https://github.com/openfootball/champions-league) | UEFA Champions League results 2011/12 onward | CC0-1.0 (public domain). Community maintained, so it is tagged as a community source. |
| ClubElo (http://clubelo.com) | Daily Elo ratings and fixture probabilities (scheduled collector) | Free with attribution. Credit: clubelo.com. |
| Sportmonks, The Odds API, Sportradar | Planned paid providers | Not subscribed. Adapters are disabled until the owner approves a subscription. |

QUANT90 PRO is a research and paper-testing tool. It does not connect to bookmaker accounts,
place wagers, or handle money, and nothing it produces is a promise of profit.

## Multi-sport sources (added 2026-12-10)

| Source | Use | Terms we follow |
|---|---|---|
| **nflverse** (nflverse/nflverse-data, release `schedules`) | NFL schedule, results, closing and pre-game lines | CC BY 4.0. Credit: nflverse. |
| **F1DB** (f1db/f1db) | Formula 1 races and classifications | CC BY 4.0. Credit: F1DB (f1db.com). |
| **Retrosheet** game logs (via chadwickbureau/retrosheet) | MLB results 2000–2025 | "The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at www.retrosheet.org." |
| **FiveThirtyEight** (fivethirtyeight/data, `nba-elo`) | NBA games 1946–2015 and 538 Elo forecasts | CC BY 4.0. Credit: FiveThirtyEight. |
| **martj42/international_results** | Men's international football results | CC0 1.0. |
| **StatsBomb open data events** | Shot counts and StatsBomb xG per team and player | Same StatsBomb terms as above (research only, credit and logo, no redistribution). |

## QUANT90 GLOBAL sources (added 2026-12-10)

| Source | Use | Terms we follow |
|---|---|---|
| **openfootball/football.json** | Top-5 league fixtures and results 2025/26 and 2026/27 | CC0 1.0. Community maintained; results can lag. |
| **Tennis Abstract Match Charting Project** (JeffSackmann/tennis_MatchChartingProject) | Charted ATP/WTA matches, set scores, serve/return statistics | CC BY-NC-SA 4.0. Credit: "The Tennis Abstract Match Charting Project". **Non-commercial use only**; derived material must carry the same licence. |
| **nflverse** (release `stats_team`) | NFL team-game EPA and box statistics | CC BY 4.0. Credit: nflverse. |
| **Jolpica F1** (api.jolpi.ca) | F1 calendar and results | Free API; respects 4 req/s and 500 req/h. Credit: Jolpica (Ergast-compatible). |
| **Cricsheet** (cricsheet.org) | Cricket match data | ODbL 1.0. Credit: Cricsheet. Derived databases shared publicly must be offered under ODbL. |
| **Lichess open database** (database.lichess.org) | Over-the-board broadcast games | CC0. |
| **The Odds API** (the-odds-api.com) | Pre-match multi-bookmaker prices, free tier | Account terms of the key holder; used for personal research; 500 credits/month cap respected. |
