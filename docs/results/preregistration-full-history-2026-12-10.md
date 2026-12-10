# Pre-registration: walk-forward re-run with full Football-Data history (2026-12-10)

Written before either run below was started. Research and paper-testing only.

**Data.** Football-Data.co.uk top 5 leagues, 1993/94 to 2026/27 (170 files, SHA-256 in the local
MANIFEST). 59,736 completed fixtures after the parser fix (868 rows in nine 2002/03–2004/05 files were
previously dropped by `on_bad_lines="skip"`; those seasons were never used by earlier runs).

**Unchanged protocol.** Everything in `quant90.backtest.walkforward` stays as it was for run
`30329b81` (docs/results/backtest-baselines-2026-12-10.md): monthly refits, Pinnacle closing 1X2 de-vigged
with the power method, test seasons from 2014/15, discovery to 2018/19, holdout from 2019/20, 5% edge
paper-bet rule, BH correction, 2,000 cluster-bootstrap resamples.

**Runs.**
* **A, replication:** `first_season = 2012/13` (as before), on the rebuilt database. Expected: the
  same conclusion as run `30329b81`. The test window now also includes 2026/27 to date, which has
  no Pinnacle close and so falls out of the comparison set by construction.
* **B, full history:** `first_season = 1993/94`, same test window. The only change is that models
  (Elo warm-up especially) see the earlier seasons when training.

**Hypothesis for B.** Longer history improves the models a little (mostly Elo in the first test
seasons) but does not close the gap to the Pinnacle close. Pass/fail is read from the holdout log
loss difference model − market_close and its 95% CI: the market is "beaten" only if the CI lies
entirely below zero.

Earlier predictions and reports are not modified; both runs append new rows to the ledger under new
run ids.
