# 22. Hypothesis registry (Blacksmith and internal)

Source of truth: `research/blacksmith/claims.json`, `PREREGISTRATION.md`, `FINDINGS.md`. Original source: public YouTube transcripts of Ben Potter (Blacksmith Bets) read through the browser transcript panel; Instagram, Telegram and paid channels were unreadable and were **not** accessed. Direct statements, our interpretation, and test results are kept apart in the lab files. Blacksmith is a hypothesis source, not an authority on profitable strategies. Negative findings are preserved.

| ID | Claim (interpretation of the source) | Data needed | Method | Result (holdout, 2026-12-10) | Limits |
|---|---|---|---|---|---|
| C01 | Favourites are -EV, value is on underdogs | closing odds, results | calibration and flat-stake ROI by price bin | **Contradicted** (underdogs -5.6%, favourites -1.1%) | football top-5 only |
| C02 | Hit rate does not equal profitability | same | hit rate vs ROI by bin | **Supported** | trivial by construction |
| C03 | H2H is the most important data point | results history | add H2H to the closing price | **Contradicted** (slightly worse) | |
| C04 | Back underdogs with a winning H2H | same | ROI of the rule | **Not supported** | |
| C05 | ~20 matches of venue form beats 5 or 10 | results | form windows | **Partly supported** alone; adds nothing to the market price | |
| C06 | Smaller leagues are less efficient | closing odds, Greek league | calibration slope | **Not supported** | one smaller league |
| C07 | Fade big public clubs | results, prior-season rank | ROI of opponents | **Inconclusive** | not significant |
| C12 | Drifting prices are traps | opening and closing odds | drift vs outcome | **Not supported** (p = 0.49) | |
| C13 | Strong home favourites start slowly | goal timing | first-half share | **Not supported** | |
| C15 / H12 | Star-player absence is mispriced | StatsBomb lineups, xG | ROI and points vs market | **Not supported** (CIs include zero) | tiny StatsBomb sample; research-only data |
| C16 | Own tracked 22% ROI | none (no public ledger) | - | **Unverifiable** | 73-bet month CI about -4% to +34% |
| C18 | "The bookies tell you who will win" | closing odds | calibration, vs Elo | **Partly supported, reframed**: closing prices calibrated and beat our Elo | |
| C08-C11, C14, C17 | splits, handle, lineups, media collusion | ticket/money splits, intent evidence | - | **Untestable** without licensed splits | Sportradar quote pending |

Multiple-testing note: 18 claims were examined, so a lone significant result would need adjustment. None needed it, because none survived.
Process rule: a new hypothesis is added with its method and thresholds **before** it is tested, and is tested once on the holdout.
