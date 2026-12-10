# Pre-registered hypotheses (written 2026-12-09, before any test was run)

## Data and periods
- Football-Data.co.uk CSVs for EPL (E0), La Liga (SP1), Bundesliga (D1), Serie A (I1), Ligue 1 (F1), Greek Super League (G1), seasons 2012/13–2025/26. All 84 files are byte-identical to football-data.co.uk (see `data/MANIFEST.csv`).
- **Discovery period:** 2012/13–2018/19. **Holdout period:** 2019/20–2025/26. Anything fitted (coefficients, thresholds) is fitted on discovery only and evaluated once on holdout.
- **Prices:** primary = Pinnacle closing (PSCH/PSCD/PSCA). Sensitivity = Bet365 pre-match (B365H/D/A), which is available in every season. Rows missing the required price are dropped and counted.
- **Fair probabilities:** de-vigged by the power method (also proportional, for sensitivity).
- **Returns:** flat 1-unit stakes, hypothetical, paper only. 95% CIs by bootstrap over match dates (2,000 resamples, seed 20261209).
- **Multiple testing:** Benjamini–Hochberg at q = 0.05 across all primary p-values (H1, H3b, H4a, H4b, H6, H7, H8, H9).

## Hypotheses
| ID | Claim | Primary test | Claim supported if |
|---|---|---|---|
| H1 | C01: favourites are -EV and value is on underdogs | ROI of backing every 1X2 selection, by implied-probability bin (<0.20, 0.20–0.33, 0.33–0.50, 0.50–0.65, ≥0.65). Primary statistic: ROI(p<0.33) minus ROI(p≥0.50) | Difference > 0 with CI above 0, **and** underdog ROI > 0 |
| H2 | Bookmaker pricing / margins (descriptive) | Overround by league and bookmaker; how margin is loaded across favourite/draw/underdog | Descriptive only, no p-value |
| H3 | C06: smaller leagues are less efficient | (a) overround G1 vs top 5; (b) calibration slope of logit(fair p) in a logistic fit of outcomes, G1 vs top 5 pooled, holdout | Higher G1 overround (descriptive), and G1 calibration slope significantly ≠ 1 while top 5 is not |
| H4 | C03/C04: head-to-head matters | (a) Adding a recent-H2H score (wins minus losses in up to 3 previous league meetings within 730 days) to logit(Pinnacle fair p): holdout log loss vs market-only. (b) Rule: back underdogs (fair p < 0.40) with H2H score ≥ +1 from ≥ 2 meetings, at Pinnacle closing | (a) Holdout log loss improves with CI excluding 0. (b) Holdout ROI > 0 with CI above 0 |
| H5 | C01/C02: hit rate vs profitability | Hit rate and ROI side by side for the H1 bins | Shown descriptively: hit rate rises with p while ROI does not |
| H6 | C07: betting against "reputation" clubs | Reputation club = finished top 3 in the same league the previous season (ex ante). Rule: back their opponent. Statistic: ROI minus the ROI of all bets in the same probability bins (excess return) | Excess return > 0 with CI above 0 on holdout |
| H7 | C12: drifting prices are a trap | Side's Pinnacle price lengthened ≥ 5% from opening (PSH) to close (PSCH). Logistic fit of outcome on logit(close fair p) + log(close/open) | Negative, significant coefficient on drift (drifters win *less* than their closing price implies) |
| H8 | C13: strong home favourites start slowly | Home favourites with fair p ≥ 0.60: share of opponent's goals scored in 1H vs the same share across all matches | Opponents of strong favourites score a significantly larger share of their goals in 1H than the league-wide 1H share |
| H9 | C05: 20-match form beats 5/10 | Logistic models of home-win on venue-specific points-per-game over last 5, 10 or 20 matches, fitted on discovery, log loss on holdout; and each added to the market | 20-match model has lower holdout log loss than 5 and 10; and adds information beyond the market |
| H10 | C16: track record | Sample-size arithmetic for the stated 48-25 record at 14.9% ROI | Descriptive: CI of ROI given n |
| H11 | C18: "bookies tell you who will win" | Calibration of Pinnacle closing fair probabilities on holdout (reliability by decile, ECE), compared with an Elo baseline and league base rates | Descriptive: is the market well calibrated and better than the baselines? |

## Conventional benchmarks
Every predictive comparison reports: league base rates, an Elo model (K = 20, home advantage fitted on discovery, mapped to 1X2 via multinomial logistic regression fitted on discovery), and Pinnacle closing fair probabilities.

## What would count as failure
Failed and null results are reported in full in `results/` and the findings report. No hypothesis is dropped after seeing its result.

## Addendum H12 (written 2026-12-10, before running the test)

**Claim C15:** a missing star player changes performance only marginally, so markets overreact.

**Data:** StatsBomb open data line-ups and shot xG for the complete 2015/16 seasons of the
Premier League, La Liga, Bundesliga, Serie A and Ligue 1, joined to Football-Data.co.uk Pinnacle
closing 1X2 prices.

**Definition:** for each team and match, the "star" is the player with the highest cumulative
StatsBomb xG in that team's earlier league matches of the season (requires at least 8 earlier
matches; no information from the match itself or later). "Star absent" = the star is not in
that match's starting XI.

**Test:** if markets overreact, backing the team whose star is absent at Pinnacle closing win
odds has positive expected return, and its points exceed the market-implied expected points.
Outcome measures: flat-stake ROI with 95% cluster-bootstrap CI (clusters = match dates) and mean
(actual points − market-expected points). Supported only if the ROI CI lies above zero.
Single test, no parameter search.
