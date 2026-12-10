# Full Football-Data history, ClubElo diagnosis and backtest re-run (2026-12-10)

Research and paper-testing only. Protocol fixed beforehand in
`preregistration-full-history-2026-12-10.md`. Earlier reports in this folder are unchanged.

## 1. Football-Data.co.uk history (facts)

* Downloaded 170 files from the original site: top 5 leagues, 1993/94 to 2026/27 (2026/27 to
  2026-12-07). SHA-256 and byte counts in the local `data/raw/football_data_uk/MANIFEST.csv`.
  The 70 files of 2012/13–2025/26 that earlier sessions verified are byte-identical.
* The site now redirects `www.football-data.co.uk` to `football-data.co.uk`; both hosts must be
  allowed by the network policy (the `quant90-global` environment now allows both).
* **Parser bug fixed.** `pd.read_csv(on_bad_lines="skip")` silently dropped 868 rows in nine files
  (D1, E0, F1, I1, SP1 between 2002/03 and 2004/05) whose rows carry more cells than the header.
  All extra cells were empty, so they are now trimmed; a row with data in extra cells is rejected,
  never guessed. These seasons were not loaded before, so no earlier result is affected.
* Validation per season: fixture count equals n × (n − 1) for every season except Ligue 1 2019/20
  (279 of 380, season curtailed in March 2020) and the current 2026/27; no duplicate pairings; no
  team plays twice on a date; every team belongs to one competition.
* Team names: 243 teams. Three reviewed aliases added: `Villareal` → Villarreal (1998/99 spelling),
  `Dusseldorf` → Fortuna Dusseldorf (1995/96–1996/97), `Leipzig` → VfB Leipzig (1993/94; a different
  club from RB Leipzig, kept separate on purpose). `M'Gladbach`/`M'gladbach` already normalise to one team.
* Database: 59,736 completed fixtures, 1,514,258 price rows, ingest status ok with 0 errors.
  Bookmaker 1X2 prices start in 2000/01 (William Hill), 2002/03 (bet365), 2005/06 (market average);
  Pinnacle (pre-match and close) covers 2012/13 to 2026-01-14 only. 1993/94–1999/00 have results
  but no prices.

## 2. ClubElo (diagnosis)

* api.clubelo.com resolves to 37.128.134.74. From this session's egress proxy, every request on
  port 80 and 443 ended in a TCP **connect timeout** (proxy: "upstream connect error … connection
  timeout"); three spaced retries with an 80 s connect window gave the same. GitHub's runners and a
  third, separate fetcher also got no HTTP response. Other allowed hosts (Jolpica, Football-Data)
  answered normally from the same session at the same time.
* A rate limit or block by the API itself would come back as an HTTP status (429/403). A connect
  timeout means no HTTP exchange happened, so this is not a rate-limit problem and cannot be
  fixed with slower or fewer requests. The most likely cause is that the server does not accept
  connections from cloud-provider networks (or is down); from here the two cannot be told apart.
* Changes: the collector now fetches ratings before fixtures, stops at the first failure, and
  labels the error (`network_unreachable`, `rate_limited`, `forbidden`, `provider_error`). Request
  rate is unchanged: at most two requests per day. No mirror or scraped copy was used.
* What would work: running `quant90 collect --sources clubelo` from a residential network (e.g.
  Elias's own computer). The ingestion into `team_rating` is implemented and tested.

## 3. Walk-forward backtest vs Pinnacle (facts)

Same protocol as run `30329b81`; test seasons 2014/15 onward, 22,246 test fixtures, compared on
18,973 where every model and both Pinnacle benchmarks had a probability (2026/27 has no Pinnacle
close and drops out). Code: a310fe3 plus this change set (parser fix, aliases).

| holdout 2019/20+ (n = 11,303) | log loss | Δ vs Pinnacle close [95% CI] |
|---|---|---|
| Pinnacle close | 0.9691 | – |
| blend_market (A and B) | 0.9717 | +0.0027 [+0.0012, +0.0043] |
| ensemble_indep, run A (2012/13 start) | 0.9890 | +0.0200 [+0.0165, +0.0232] |
| ensemble_indep, run B (1993/94 start) | 0.9888 | +0.0198 [+0.0164, +0.0229] |
| dixon_coles (A and B) | 0.9914 | +0.0224 [+0.0185, +0.0258] |
| elo_logit, run A | 0.9915 | +0.0225 [+0.0189, +0.0261] |
| elo_logit, run B | 0.9959 | +0.0269 [+0.0230, +0.0308] |

* Run A reproduces the earlier conclusion (holdout close 0.969 vs Dixon–Coles 0.991).
* Run B (full history) does not help: Dixon–Coles is unchanged (its time-decayed window ignores old
  seasons), the ensemble moves by 0.0002, and Elo gets **worse**, most likely because its logistic
  mapping is fitted on all training years, including the 1990s when draw rates and home advantage
  were different. The pre-registered hypothesis (small gain, gap not closed) is half wrong: there
  was no gain.
* Paper bets on 5% model–market disagreements lost money in the holdout for every model, CIs
  entirely below zero (run B: Elo −8.0%, Dixon–Coles −8.3%, ensemble −10.3%), with negative CLV.

## 4. Interpretation

The market still beats every model, in both periods and in both runs. More history does not change
that. Full reports: `backtest-replication-2026-12-10.md` (run `2fb7967c`) and
`backtest-full-history-2026-12-10.md` (run `03c87f35`). Ledger verified: 1,134,144 rows, chain intact.

## 5. Coverage matrix (quant90 coverage, 2026-12-10)

Football-Data only: StatsBomb (xG, line-ups) and openfootball UCL were not re-ingested into this rebuilt database, so `xg` and `lineups` read `none` here.

```
                                                                     0                             1                             2                             3                             4
comp                                                                D1                            E0                            F1                            I1                           SP1
seasons                                                             34                            34                            34                            34                            34
fixtures                                                         10206                         12844                         11964                         11866                         12856
first_season                                                   1993/94                       1993/94                       1993/94                       1993/94                       1993/94
last_season                                                    2026/27                       2026/27                       2026/27                       2026/27                       2026/27
results                                   1993/94–2026/27 (34 seasons)  1993/94–2026/27 (34 seasons)  1993/94–2026/27 (34 seasons)  1993/94–2026/27 (34 seasons)  1993/94–2026/27 (34 seasons)
half_time                                 1995/96–2026/27 (32 seasons)  1995/96–2026/27 (32 seasons)  1995/96–2026/27 (32 seasons)  1995/96–2026/27 (32 seasons)  1995/96–2026/27 (32 seasons)
referee                                    2000/01–2001/02 (2 seasons)  2000/01–2026/27 (27 seasons)                          none   2005/06–2006/07 (2 seasons)                          none
match_stats                               2000/01–2026/27 (26 seasons)  2000/01–2026/27 (27 seasons)  2005/06–2026/27 (22 seasons)  2005/06–2026/27 (22 seasons)  2005/06–2026/27 (22 seasons)
xg                                                                none                          none                          none                          none                          none
odds:pinnacle:FT:1X2:closing              2012/13–2025/26 (14 seasons)  2012/13–2025/26 (14 seasons)  2012/13–2025/26 (14 seasons)  2012/13–2025/26 (14 seasons)  2012/13–2025/26 (14 seasons)
odds:pinnacle:FT:1X2:pre_match_snapshot   2012/13–2025/26 (14 seasons)  2012/13–2025/26 (14 seasons)  2012/13–2025/26 (14 seasons)  2012/13–2025/26 (14 seasons)  2012/13–2025/26 (14 seasons)
odds:bet365:FT:1X2:closing                 2019/20–2026/27 (8 seasons)   2019/20–2026/27 (8 seasons)   2019/20–2026/27 (8 seasons)   2019/20–2026/27 (8 seasons)   2019/20–2026/27 (8 seasons)
odds:market_avg:FT:1X2:closing             2019/20–2026/27 (8 seasons)   2019/20–2026/27 (8 seasons)   2019/20–2026/27 (8 seasons)   2019/20–2026/27 (8 seasons)   2019/20–2026/27 (8 seasons)
odds:pinnacle:FT:TOTAL:2.5:closing         2019/20–2025/26 (7 seasons)   2019/20–2025/26 (7 seasons)   2019/20–2025/26 (7 seasons)   2019/20–2025/26 (7 seasons)   2019/20–2025/26 (7 seasons)
odds:market_avg:FT:AH:pre_match_snapshot  2005/06–2026/27 (22 seasons)  2005/06–2026/27 (22 seasons)  2005/06–2026/27 (22 seasons)  2005/06–2026/27 (22 seasons)  2005/06–2026/27 (22 seasons)
odds:pinnacle:FT:AH:closing                2019/20–2025/26 (7 seasons)   2019/20–2025/26 (7 seasons)   2019/20–2025/26 (7 seasons)   2019/20–2025/26 (7 seasons)   2019/20–2025/26 (7 seasons)
lineups                                                           none                          none                          none                          none                          none
splits                                                         missing                       missing                       missing                       missing                       missing
live                                                    not_configured                not_configured                not_configured                not_configured                not_configured
```

## 6. Note: the 0.9846 "tie" (checked 2026-12-10 16:30 UTC)

In both reports' "all" table, poisson, dixon_coles and (in run A) elo_logit print the same log loss,
0.9846. This is rounding to four decimals, not shared predictions. From the ledger rows of both runs
(64,797 and 64,845 fixture-outcome probabilities per model): no row is identical between any two of
the three models; mean absolute difference Poisson vs Dixon–Coles 0.009 (max 0.06, Dixon–Coles' rho
term is small), Elo vs either 0.038–0.046 (max 0.43–0.48). Exact gaps to the Pinnacle close, all
periods, run A: elo_logit +0.022442, poisson +0.022403, dixon_coles +0.022446. The same 0.9846 tie
already appears in `backtest-stacked-2026-12-10.md`, which predates the parser fix, and the 1990s–2000s
rows the fix restored are never in the test window (2014/15 onward). The "all" table (0.9846) and the
holdout table (Dixon–Coles 0.9914, matching the MVP's 0.991) are different periods. No numbers change.
A tie check should compare predictions, or metrics at full precision, not the 4-decimal table.
