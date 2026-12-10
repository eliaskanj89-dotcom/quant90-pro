# Blacksmith Bets (Ben Potter): Claims Laboratory, First Results

**Run date: 9 Dec 2026. Paper testing only: no bets were placed. All returns are hypothetical, at flat 1-unit stakes.**

## Bottom line
I tested 11 pre-registered hypotheses built from 18 claims across four of his YouTube videos.
- **Supported:** 1 claim. Hit rate is not profitability.
- **Partly supported:** 2 claims.
  - Longer form windows predict better than short ones, but they add nothing once you have the market price.
  - Closing prices are well calibrated. That is not the same as bookmakers knowing who will win.
- **Inconclusive:** 1 claim. Betting against last season's top clubs.
- **Not supported:** 4 claims. Smaller-league inefficiency, H2H underdogs, drifting prices as traps, and favourites starting slowly.
- **Contradicted:** 2 claims. That value lies with underdogs, and that H2H is the most important data point.
- **Untestable with the data available:** 8 claims. These cover all the betting-splits, liability and "bait" claims, the media-collusion allegation, player absence, professional ROI norms, and his own track record.

The central "fade the public / follow the bookies' bait" method depends on betting-splits data. **No licensed historical splits data for European football is available, so that core cannot be tested yet.** The parts I could test either failed or ran against him.

## Data
- **Source:** Football-Data.co.uk, for EPL, La Liga, Bundesliga, Serie A, Ligue 1 and the Greek Super League, seasons 2012/13 to 2025/26. That is **27,554 matches** with Pinnacle closing odds.
- **Integrity:** the 84 files came from a public GitHub mirror, and every one was checked byte-for-byte (SHA-256) against football-data.co.uk on 9 Dec 2026. All 84 matched.
- **Gap:** Pinnacle closing odds stop in early January 2026 (late October 2025 for Greece), so the holdout runs to January 2026.
- **Periods:** discovery is 2012/13 to 2018/19 and holdout is 2019/20 to January 2026. Fitted things were fitted on discovery only.
- **Multiple testing:** Benjamini–Hochberg at q = 0.05 across 8 primary tests. Only H1 survives.

## Results by claim

| Claim | Status | Key evidence (holdout unless stated) |
|---|---|---|
| C01: favourites are -EV, value is on underdogs | **Contradicted** | Underdogs (p<0.33) returned −5.6% and favourites (p≥0.50) −1.1%. The gap is −4.5 pp (CI −7.1 to −1.9), significant after BH. Longshots (p<0.20) lose about 10% at Pinnacle and about 16% at Bet365. This is the classic favourite–longshot bias, the opposite of the claim |
| C02: hit rate ≠ profitability | **Supported** | Hit rate climbs from 13% to 75% across the probability bins while ROI stays at or below zero in every bin |
| C03: H2H is the most important data point | **Contradicted** | Adding recent H2H to the closing price made predictions slightly *worse* on holdout. In discovery its coefficient was small and negative, so the market already prices H2H, if anything too much |
| C04: back underdogs with a winning H2H | **Not supported** | ROI was −10.2% in discovery (CI −16.6 to −3.7) and −2.5% in holdout (CI −8.9 to +4.2) |
| C05: use ~20 matches of venue form, not 5 or 10 | **Partly supported** | On its own, 20-match form beats 10 and 5 (log loss 1.005 vs 1.017 vs 1.036). Added to the market price it contributes nothing (Δ = 0.00002) |
| C06: smaller leagues are less efficient | **Not supported** | Greek margins are higher (Pinnacle 3.8% vs 2.4%), but Greek closing prices are just as well calibrated (slope 1.008, CI 0.91 to 1.11), and simple rules lose more there. Only one smaller league was tested |
| C07: fade big "public" clubs | **Inconclusive** | Backing opponents of last season's top 3 beat same-price bets by +6.6% in discovery and +1.7% in holdout. Neither is significant, and absolute ROI was about −7% |
| C12: drifting prices are traps | **Not supported** | Opening-to-closing drift adds no information beyond the closing price (p = 0.49). Drifters and steamers both lose roughly the margin |
| C13: strong home favourites start slowly | **Not supported** | Opponents of strong home favourites scored 43.7% of their goals before half-time, vs 44.7% for away sides overall. The difference is not significant and points the other way |
| C16: tracked 22% ROI; 48–25 month at +14.9% | **Unverifiable** | No public ledger. The 73-bet month has a 95% CI for ROI of about −4% to +34% (p = 0.09 vs break-even), too few bets to separate skill from luck |
| C18: "the bookies tell you who will win" | **Partly supported, reframed** | Closing prices are well calibrated (ECE 0.5 pp) and beat Elo (log loss 0.9635 vs 0.9888) and base rates (1.077). But 25% of the strongest favourites still lost. Calibration is not foresight |
| C08–C11, C14, C15, C17 | **Untestable** | These need splits or handle data, lineup histories, or evidence of intent (media collusion) |

## Benchmarks (holdout log loss, 11,873 matches)
| Model | Log loss |
|---|---|
| Pinnacle closing, de-vigged | **0.9635** |
| Market + 20-match form | 0.9655 |
| Elo | 0.9888 |
| 20-match venue form | 1.0049 |
| 5-match venue form | 1.0359 |
| League base rates | 1.0773 |

## Limitations
- The quotes come from four videos, through YouTube's auto-captions. His Instagram, his Telegram posts and Telemetr could not be read, so claims made only there are missing.
- He bets at soft bookmakers, MMA and US sports as well. This lab covers football 1X2 only, at Pinnacle closing prices plus a Bet365 sensitivity check. Better early prices or line shopping could change absolute returns. They would not change the relative findings (H1, H3, H4).
- Proxies: "public club" is defined as last season's top 3, and "trap" is price movement without bet counts.
- Only one smaller league (Greece) was tested. Lower English divisions would be a better test of the liquidity claim.

## What would make the untestable claims testable
1. A licensed splits feed with history, such as a Sportradar Betting Insights quote, or his own published splits screenshots with timestamps.
2. His full bet ledger: date, time placed, price, stake, market and result.
3. Lineup and availability history from a paid provider, for the player-absence claim.

## Update 2026-12-10: H12 (claim C15, star-player absences)

Pre-registered in PREREGISTRATION.md (addendum H12) before running. Data: StatsBomb open-data
line-ups and xG for the complete 2015/16 top-5 league seasons, Pinnacle closing 1X2 prices.

| Group | Team-matches | Flat-stake ROI backing the team | 95% CI | Points minus market-expected | 95% CI |
|---|---|---|---|---|---|
| Top-xG player did not start | 718 | −3.0% | −17.3% to +12.3% | −0.02 | −0.10 to +0.06 |
| Top-xG player started | 1,702 | −5.1% | −11.0% to +0.9% | +0.00 | −0.04 to +0.04 |

**Verdict: not supported.** Teams missing their main attacking player performed in line with the
market's expectation. There is no sign the market over-reacted. The test covers one season, so
the CI is wide, and "did not start" includes rotation as well as injury.
