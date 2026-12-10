# Backtest report `30329b81fee34309b327735dfa1ba489`

> Research and paper-testing only. No wagers were placed and no money was involved. Past performance in a backtest does not predict future results.

Created 2026-12-10 09:44 UTC · code `b23e46c3ba` · competitions E0, SP1, D1, I1, F1 · test seasons from 2014/15 · de-vig `power`

## Facts (computed)

* Test fixtures: 21589; compared on the 20127 where every model and both Pinnacle benchmarks had a probability.
* Abstentions (no probability, never filled): base_rates 0, elo_logit 0, poisson 585, dixon_coles 585, market_close 856, market_pre 872

### Accuracy: all (n = 20127)

| model | log loss | Brier | RPS |
|---|---|---|---|
| market_close | 0.9635 | 0.5723 | 0.1940 |
| market_pre | 0.9659 | 0.5738 | 0.1947 |
| dixon_coles | 0.9855 | 0.5871 | 0.2006 |
| poisson | 0.9855 | 0.5871 | 0.2006 |
| elo_logit | 0.9859 | 0.5872 | 0.2006 |
| base_rates | 1.0701 | 0.6472 | 0.2297 |

### Accuracy: discovery (n = 8824)

| model | log loss | Brier | RPS |
|---|---|---|---|
| market_close | 0.9565 | 0.5676 | 0.1923 |
| market_pre | 0.9587 | 0.5691 | 0.1931 |
| poisson | 0.9773 | 0.5817 | 0.1985 |
| dixon_coles | 0.9780 | 0.5821 | 0.1986 |
| elo_logit | 0.9786 | 0.5822 | 0.1989 |
| base_rates | 1.0637 | 0.6425 | 0.2279 |

### Accuracy: holdout (n = 11303)

| model | log loss | Brier | RPS |
|---|---|---|---|
| market_close | 0.9691 | 0.5760 | 0.1952 |
| market_pre | 0.9715 | 0.5775 | 0.1959 |
| dixon_coles | 0.9914 | 0.5910 | 0.2022 |
| elo_logit | 0.9915 | 0.5911 | 0.2020 |
| poisson | 0.9920 | 0.5914 | 0.2022 |
| base_rates | 1.0751 | 0.6509 | 0.2311 |

### Log loss minus Pinnacle closing (positive = worse than the market), 95% CI

| period | model | diff | CI | verdict |
|---|---|---|---|---|
| all | base_rates | 0.1066 | [0.1009, 0.1124] | market better |
| all | elo_logit | 0.0223 | [0.0197, 0.0250] | market better |
| all | poisson | 0.0220 | [0.0194, 0.0247] | market better |
| all | dixon_coles | 0.0220 | [0.0194, 0.0247] | market better |
| all | market_pre | 0.0023 | [0.0013, 0.0034] | market better |
| discovery | base_rates | 0.1073 | [0.0977, 0.1161] | market better |
| discovery | elo_logit | 0.0222 | [0.0180, 0.0267] | market better |
| discovery | poisson | 0.0209 | [0.0172, 0.0251] | market better |
| discovery | dixon_coles | 0.0215 | [0.0178, 0.0256] | market better |
| discovery | market_pre | 0.0022 | [0.0006, 0.0036] | market better |
| holdout | base_rates | 0.1061 | [0.0986, 0.1138] | market better |
| holdout | elo_logit | 0.0225 | [0.0188, 0.0261] | market better |
| holdout | poisson | 0.0229 | [0.0192, 0.0266] | market better |
| holdout | dixon_coles | 0.0224 | [0.0184, 0.0258] | market better |
| holdout | market_pre | 0.0024 | [0.0010, 0.0039] | market better |

### Paper bets (stake 1 when p × Pinnacle pre-match odds − 1 ≥ 0.05)

| model | period | bets | ROI | ROI CI | hit rate | CLV |
|---|---|---|---|---|---|---|
| base_rates | all | 25129 | -7.4% | [-9.8%, -5.1%] | 20.9% | -5.4% |
| base_rates | discovery | 11036 | -6.3% | [-10.1%, -2.6%] | 21.1% | -4.6% |
| base_rates | holdout | 14093 | -8.3% | [-11.4%, -4.8%] | 20.8% | -6.1% |
| elo_logit | all | 17840 | -7.7% | [-10.4%, -5.1%] | 27.8% | -4.5% |
| elo_logit | discovery | 7918 | -5.5% | [-9.5%, -1.2%] | 28.5% | -3.8% |
| elo_logit | holdout | 9922 | -9.5% | [-12.6%, -6.3%] | 27.3% | -5.0% |
| poisson | all | 17987 | -7.9% | [-10.6%, -5.3%] | 27.3% | -4.4% |
| poisson | discovery | 8091 | -6.5% | [-10.6%, -2.8%] | 27.5% | -3.4% |
| poisson | holdout | 9896 | -9.0% | [-12.5%, -5.2%] | 27.2% | -5.2% |
| dixon_coles | all | 18509 | -7.2% | [-9.9%, -4.7%] | 26.8% | -4.3% |
| dixon_coles | discovery | 8306 | -5.8% | [-9.5%, -2.1%] | 27.2% | -3.3% |
| dixon_coles | holdout | 10203 | -8.3% | [-11.7%, -4.7%] | 26.5% | -5.0% |

### Calibration (ECE per outcome, 10 quantile bins)

| model | H | D | A |
|---|---|---|---|
| base_rates | 0.0119 | 0.0104 | 0.0094 |
| elo_logit | 0.0156 | 0.0106 | 0.0107 |
| poisson | 0.0124 | 0.0179 | 0.0154 |
| dixon_coles | 0.0132 | 0.0128 | 0.0121 |
| market_close | 0.0062 | 0.0096 | 0.0079 |
| market_pre | 0.0088 | 0.0052 | 0.0081 |

Multiple testing: 23 tests, Benjamini–Hochberg; 23 with q < 0.05.

## Interpretation

* In the holdout period the Pinnacle closing line was more accurate than: base_rates, elo_logit, poisson, dixon_coles. These models do not beat the market benchmark.
* Disagreeing with the market produced losing paper bets with CIs entirely below zero: base_rates (-8.3%), elo_logit (-9.5%), poisson (-9.0%), dixon_coles (-8.3%). Disagreement with bookmakers is not evidence of value here.
* A backtest on historical prices cannot show what prices were actually available or for what stake.
