# Cross-sport validation (2026-12-10)

Research only. Binary home-win forecasts, scored out of sample (Elo mapping fitted on earlier
seasons only). Lower log loss and Brier are better. 95% CI by cluster bootstrap over dates.

| Competition | Test seasons | n | Our Elo log loss | Reference | Reference log loss | Elo − reference | Verdict |
|---|---|---|---|---|---|---|---|
| NFL | 2006–2026 | 5,473 | 0.6304 | closing moneyline (nflverse, power de-vig) | 0.6094 | +0.0210 [0.0154, 0.0268] | market better |
| NBA | 1990–2015 | 32,196 | 0.5977 | FiveThirtyEight Elo | 0.5903 | +0.0074 [0.0061, 0.0086] | 538 better |
| MLB | 2005–2025 | 49,490 | 0.6809 | none available | – | – | ECE 0.005 (well calibrated, little skill) |

Football (club, holdout 2019/20–2025/26): the best independent model (`ensemble_indep`, Dixon–Coles + Elo
stacked on earlier months) trails the Pinnacle pre-match price by 0.0175 log loss [0.0143, 0.0205].
A market-informed blend adds nothing over the market itself (+0.0002 [−0.0005, 0.0010]).
Full table: `backtest-stacked-2026-12-10.md`.

Interpretation: across four sports, simple rating models do not reach the accuracy of the
betting market or of a mature published model. No source of edge is shown here.
