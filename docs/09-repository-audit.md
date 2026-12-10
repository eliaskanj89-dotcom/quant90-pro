# 09 Repository audit (QUANT90 GLOBAL, 2026-12-10)

Method: shallow `git clone --no-checkout` of each repository from github.com, then read the licence
file, the R `DESCRIPTION` licence field where relevant, the README data section and the date of the last
commit. No third-party package code was installed or executed; QUANT90 reads published **data files**
only, with checksums. GitHub code search was used for the sports with no named repository.

Classification: **historical** (published after the season or frozen), **scheduled** (future fixtures),
**delayed** (results appear minutes to days after the event), **live** (in-play updates). None of the
adopted sources is live.

## Adopted (data integrated and tested)

| Repository | Last commit | Licence | Upstream | Class | How QUANT90 uses it |
|---|---|---|---|---|---|
| openfootball/football.json | 2026-12-03 | CC0 | volunteer-entered | scheduled + delayed | top-5 league fixtures 2025/26 and 2026/27 (results lag days to weeks) |
| statsbomb/open-data | 2026-09-07 | StatsBomb licence (research, credit, no redistribution) | StatsBomb | historical | events, line-ups, xG (MVP) |
| nflverse/nflverse-data | 2026-11-28 | CC BY 4.0 | nflverse (from NFL feeds) | scheduled + delayed | schedules, closing lines, team-game EPA |
| JeffSackmann/tennis_MatchChartingProject | 2026-12-09 | CC BY-NC-SA 4.0 (non-commercial) | volunteer charters | historical | 6,326 charted matches (2020s), set scores, serve/return stats |
| f1db/f1db (not in the list, adopted earlier) | release | CC BY 4.0 | F1DB | delayed | F1 races and classifications 1950–2026 |

## Adopted, waiting for network access (code + format tests; first live run on GitHub Actions)

| Source | Licence / terms | Class | Notes |
|---|---|---|---|
| jolpica/jolpica-f1 (api.jolpi.ca) | Apache-2.0 code; free API, 4 req/s, 500 req/h | delayed | current/next F1 calendar and results |
| Cricsheet (robjhyndman/cricketdata reads it) | ODbL 1.0 data | delayed | `recently_played_30_json.zip`; cricketdata itself is GPL-3 R code, not used |
| lichess-org database (lila is AGPL app code, not used) | CC0 data | delayed | monthly over-the-board broadcast PGN |
| ClubElo | free API, credit | delayed | daily ratings + fixture probabilities |
| Football-Data.co.uk | free, credit | delayed | current season results and closing prices |
| The Odds API | account terms, free 500 credits/month | snapshot | needs Elias's key |

## Reviewed, not adopted

| Repository | Licence | Reason |
|---|---|---|
| sportsdataverse/sportsdataverse-py, -R, hoopR, wehoop, fastRhockey | MIT (code) | Data comes from ESPN / NBA / NHL endpoints whose terms do not grant reuse; MIT covers the code only. |
| roclark/sportsipy | MIT | Scrapes sports-reference.com (terms prohibit scraping); unmaintained since 2022. |
| sportsdataverse/sportypy | GPL-3 | Draws playing surfaces; no data. |
| "Cornell toolkit" | – | No unambiguous repository found under that name; not assessed. |
| martineastwood/penaltyblog | MIT | Useful models (we already have Dixon–Coles); its data helpers scrape FBref/Understat. Not adopted. |
| PySport/kloppy | BSD-3 | Good loader standard; not needed (StatsBomb JSON is parsed directly). Candidate if tracking data arrives. |
| nflverse/nflreadpy, nflfastR | MIT | Readers for the same nflverse-data releases we fetch directly; no extra data. Play-by-play (for success rate) is a next step. |
| jldbc/pybaseball, BillPetti/baseballr | MIT | Scrape Baseball Savant / FanGraphs / Baseball-Reference; terms not cleared. |
| JeffSackmann/tennis_atp, tennis_wta | (CC BY-NC-SA) | Not reachable on GitHub any more (clone fails). |
| theOehrly/Fast-F1 | MIT | Uses the F1 live-timing service, whose terms are not open; Jolpica covers schedule/results. |
| br-g/openf1 | CC BY-NC-SA (code) | API republishes F1 live timing; upstream rights unclear. Not adopted. |
| pnxenopoulos/awpy | MIT | CS2 demo parser; no licensed source of demo files. |
| modelcontextprotocol/python-sdk | MIT | Already used (mcp 2.3.0). |

## GitHub search for other sports (2026-12-10)

| Sport | Best candidates | Result |
|---|---|---|
| MMA | komaksym/UFC-DataLab (MIT code, data scraped from ufcstats.com) | not adopted: upstream rights |
| Boxing, golf, rugby, volleyball, handball | small repos without licences | none adopted |
| Esports | Cito-GG datasets (no clear licence) | none adopted |

These sports stay **missing** in the coverage matrix. Nothing is scraped to fill them.
