# 15. Research methodology and what the evidence says so far

Research and paper-testing only. No real money, no bookmaker accounts. Written 2026-12-10 from results already stored in this repository; nothing below is a claim of profit.

## The short version
1. **Bookmaker closing prices are very hard to beat.** In every test so far (five football leagues, NFL, NBA) the market, or a market-derived reference, was more accurate than our models.
2. **The price gets more accurate toward kick-off and is well calibrated.** Both are what an efficient market looks like (section 3).
3. **Detecting a small edge takes thousands of events.** From the width of our own backtest interval, proving a 0.005 log-loss improvement over the market needs on the order of 9,000 matches. A few weeks of picks cannot show skill (section 6).
4. **So the product position is: transparent research, not "winners".** The prospective archive records forecasts before events, scores all of them, and makes no profit claim until pre-stated criteria are met.

## 1. Fundamental analysis (what can be encoded, what cannot)
| Factor | State |
|---|---|
| Team strength from results (Elo, goal models) | Implemented, tested. Market beats it |
| Recent form (5, 10, 20 matches) | Tested. Longer windows predict better alone but add nothing once the price is known (Blacksmith C05) |
| Head-to-head | Tested. Adds nothing beyond the price; slightly negative out of sample (C03) |
| Injuries, lineups, rest, travel, weather | **Not testable now.** No licensed feed. StatsBomb lineups are research-only. Star-player absence claim (C15) is not supported by the data we have |
| Motivation, tactics, referee | Not modelled |
| Market information (price level, margin) | Used as a reference model, never hidden |

Rule: a factor enters a published forecast only after it improves out-of-sample log-loss **over the market price**, with an interval that excludes zero. None has yet.

## 2. Sport-specific probability models
| Sport | Model | Evaluated | Result |
|---|---|---|---|
| Football (top 5) | base rates, Elo-logit, Poisson, Dixon-Coles, calibrated DC, ensemble, market blend | Walk-forward, 18,973 matches, tests from 2014/15, discovery/holdout split | Closing market better than every model; blend with market is not clearly different from the market |
| NFL | Elo; Elo + rolling EPA | Walk-forward vs closing moneyline | Market better |
| NBA | Elo vs FiveThirtyEight (frozen 2015) | Walk-forward | FiveThirtyEight better than ours |
| MLB | Elo calibration | Calibration only | No market comparison available |
| Tennis, F1, others | Surface Elo (charted matches only); results display only | Limited | No claim |

Scoring: log-loss (primary), Brier, calibration error, paired bootstrap intervals, Benjamini-Hochberg correction across tests. See docs/results/.

## 3. Market efficiency, odds movement, calibration
Full tables: `docs/results/market-efficiency-2026-12-10.md` (script `research/market_efficiency.py`, reproducible).
- **Closing vs earlier price:** closing log-loss is lower by 0.0024 (market average, 95% interval -0.0037 to -0.0012) and 0.0025 (Pinnacle, -0.0035 to -0.0016). Information gets priced in.
- **Calibration of the closing price:** recalibration slopes 1.02 (home), 1.08 (draw), 1.04 (away). All near 1. Probability bins match observed frequencies closely. A mild favourite-longshot pattern may exist at the high end (0.70-0.85 bin: 0.764 predicted, 0.780 observed) but it is small relative to the margin.
- **Movement:** after the closing price, snapshot-to-close movement has coefficient -0.03 (standard error 0.15): no information. This agrees with Blacksmith C12 (drift adds nothing).
- **Caveat:** Football-Data prices carry no capture times, so intraday movement cannot be studied until The Odds API polling runs (needs the key you are creating).

## 4. Model calibration
Our own models are reported on the public pages with the gap to the closing market (`/model-record`). A well-calibrated model that is less sharp than the market still loses to it, which is the observed situation.

## 5. Blacksmith's hypotheses (4 videos, 18 claims, 11 pre-registered tests)
Detailed in `research/blacksmith/FINDINGS.md`. Summary: 1 supported (hit rate is not profit), 2 partly supported, 1 inconclusive, 4 not supported, 2 contradicted (including "value is on underdogs" and "H2H is the most important data point"), 8 untestable because they need betting-splits or lineup data we do not have, and his stated ROI cannot be verified without a ledger. His core method (fade the public via splits) cannot be tested until a licensed splits source exists. Negative results stay published.

## 6. Statistical uncertainty and how much data is needed
- Per-match difference in log-loss between a model and the market has a standard deviation of roughly 0.25 (inferred from our backtest interval; approximate).
- To detect a true improvement of 0.005 at 95% confidence with 80% power needs about (2.8 × 0.25 / 0.005)² ≈ 20,000 matches; with 50% power about 9,000. A single league season has 380 matches.
- For return on investment the requirement is worse because outcomes are noisy and odds vary.
- Consequence: **no short track record can establish an edge**, ours or anyone else's. Hit-rate and monthly ROI claims should be read with that in mind (Blacksmith C16: a 73-bet month is consistent with anything from -4% to +34% ROI).

## 7. Out-of-sample discipline
- Walk-forward: models are refitted using only earlier matches. Discovery period (to 2018/19) and holdout (from 2019/20); parameters chosen on discovery only.
- Pre-registration files are written before each run (`docs/results/preregistration-*.md`, `research/blacksmith/PREREGISTRATION.md`). Earlier results are never rewritten; new runs add new rows to the hash-chained ledger.
- Multiple testing is corrected. A result that fails correction is reported as such.

## 8. Prospective paper testing (built)
`quant90 paper-forecast` records forecasts for scheduled events **before they start**; `quant90 paper-evaluate` scores them after the result. The collector runs both every 6 hours.
- One record per (event, model), append-only (database triggers), hash-chained; the collector prints the record count and chain status in each run summary.
- Models recorded: Elo (two-way for NFL, baseball, basketball; three-way for top-five football) and a naive base-rate model. Market price at issue time is stored when one exists (currently NFL only).
- Abstentions are recorded with reasons (for example unmatched team names). There is no daily quota: if the model cannot forecast, it says so.
- Public page `/forecast-archive` shows upcoming recorded forecasts, settled ones with results, the scorecard, and abstentions.
- Forecasts are **probabilities, not selections**. Nothing is called a pick, and nothing is staked.

### Criteria before any edge statement (fixed now, before results exist)
1. At least 1,000 scored prospective events in one sport/market, none selected after the fact.
2. Log-loss better than the market price recorded at issue time, with the 95% bootstrap interval entirely below zero.
3. Holds in both halves of the period (first and second half of events by date).
4. Reported together with every model that was tried, including the failures.
Until all four hold, the site says no edge is demonstrated.

## 9. Limits of the current setup
- Durability: the collector database lives in the GitHub Actions cache, which can be evicted. For a record that can be relied on, the archive needs a durable database (see docs/12 deployment), and the chain head hash printed in each run summary is a second, external timestamp.
- Football forecasts use ratings as of the last completed match, with no start-of-season regression; promoted clubs and unmatched names are abstentions.
- Only NFL has stored prices at issue time. Football comparisons with the market need The Odds API polling or the Football-Data fixtures file (not reachable from the cloud session).
- Elo parameters are fixed defaults, not tuned.
