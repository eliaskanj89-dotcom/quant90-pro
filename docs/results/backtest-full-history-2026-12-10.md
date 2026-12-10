# Backtest report `03c87f35c68e4a5590ec57f7d3af2482`

> Research and paper-testing only. No wagers were placed and no money was involved. Past performance in a backtest does not predict future results.

Created 2026-12-10 13:01 UTC · code `a310fe3a44` · competitions E0, SP1, D1, I1, F1 · test seasons from 2014/15 · de-vig `power`

## Facts (computed)

* Test fixtures: 22246; compared on the 18973 where every model and both Pinnacle benchmarks had a probability.
* Abstentions (no probability, never filled): base_rates 0, elo_logit 0, poisson 631, dixon_coles 631, market_close 1513, market_pre 1529, dc_calibrated 1801, ensemble_indep 1801, blend_market 3268

### Accuracy: all (n = 18973)

| model | log loss | Brier | RPS |
|---|---|---|---|
| market_close | 0.9622 | 0.5713 | 0.1937 |
| market_pre | 0.9645 | 0.5729 | 0.1944 |
| blend_market | 0.9651 | 0.5732 | 0.1945 |
| ensemble_indep | 0.9817 | 0.5845 | 0.1997 |
| dc_calibrated | 0.9838 | 0.5860 | 0.2005 |
| poisson | 0.9846 | 0.5864 | 0.2005 |
| dixon_coles | 0.9846 | 0.5864 | 0.2005 |
| elo_logit | 0.9877 | 0.5885 | 0.2014 |
| base_rates | 1.0746 | 0.6499 | 0.2311 |

### Accuracy: discovery (n = 7670)

| model | log loss | Brier | RPS |
|---|---|---|---|
| market_close | 0.9520 | 0.5645 | 0.1915 |
| market_pre | 0.9542 | 0.5661 | 0.1922 |
| blend_market | 0.9553 | 0.5667 | 0.1924 |
| ensemble_indep | 0.9711 | 0.5773 | 0.1973 |
| dc_calibrated | 0.9723 | 0.5782 | 0.1978 |
| poisson | 0.9737 | 0.5790 | 0.1979 |
| dixon_coles | 0.9746 | 0.5795 | 0.1980 |
| elo_logit | 0.9757 | 0.5802 | 0.1985 |
| base_rates | 1.0657 | 0.6434 | 0.2287 |

### Accuracy: holdout (n = 11303)

| model | log loss | Brier | RPS |
|---|---|---|---|
| market_close | 0.9691 | 0.5760 | 0.1952 |
| market_pre | 0.9715 | 0.5775 | 0.1959 |
| blend_market | 0.9717 | 0.5776 | 0.1959 |
| ensemble_indep | 0.9888 | 0.5895 | 0.2013 |
| dixon_coles | 0.9914 | 0.5910 | 0.2022 |
| dc_calibrated | 0.9916 | 0.5914 | 0.2023 |
| poisson | 0.9920 | 0.5914 | 0.2022 |
| elo_logit | 0.9959 | 0.5940 | 0.2033 |
| base_rates | 1.0806 | 0.6542 | 0.2326 |

### Log loss minus Pinnacle closing (positive = worse than the market), 95% CI

| period | model | diff | CI | verdict |
|---|---|---|---|---|
| all | base_rates | 0.1124 | [0.1064, 0.1188] | market better |
| all | elo_logit | 0.0256 | [0.0225, 0.0286] | market better |
| all | poisson | 0.0224 | [0.0196, 0.0253] | market better |
| all | dixon_coles | 0.0224 | [0.0196, 0.0253] | market better |
| all | market_pre | 0.0024 | [0.0013, 0.0034] | market better |
| all | dc_calibrated | 0.0216 | [0.0188, 0.0246] | market better |
| all | ensemble_indep | 0.0195 | [0.0169, 0.0222] | market better |
| all | blend_market | 0.0029 | [0.0017, 0.0042] | market better |
| discovery | base_rates | 0.1138 | [0.1036, 0.1241] | market better |
| discovery | elo_logit | 0.0237 | [0.0191, 0.0285] | market better |
| discovery | poisson | 0.0217 | [0.0173, 0.0260] | market better |
| discovery | dixon_coles | 0.0226 | [0.0181, 0.0269] | market better |
| discovery | market_pre | 0.0023 | [0.0005, 0.0039] | market better |
| discovery | dc_calibrated | 0.0203 | [0.0157, 0.0248] | market better |
| discovery | ensemble_indep | 0.0191 | [0.0148, 0.0235] | market better |
| discovery | blend_market | 0.0034 | [0.0012, 0.0054] | market better |
| holdout | base_rates | 0.1115 | [0.1033, 0.1197] | market better |
| holdout | elo_logit | 0.0269 | [0.0230, 0.0308] | market better |
| holdout | poisson | 0.0229 | [0.0192, 0.0265] | market better |
| holdout | dixon_coles | 0.0224 | [0.0185, 0.0258] | market better |
| holdout | market_pre | 0.0024 | [0.0010, 0.0039] | market better |
| holdout | dc_calibrated | 0.0226 | [0.0188, 0.0260] | market better |
| holdout | ensemble_indep | 0.0198 | [0.0164, 0.0229] | market better |
| holdout | blend_market | 0.0027 | [0.0012, 0.0043] | market better |

### Log loss minus Pinnacle pre-match snapshot (same information time as the models), 95% CI

| period | model | diff | CI | verdict |
|---|---|---|---|---|
| all | base_rates | 0.1101 | [0.1041, 0.1164] | market better |
| all | elo_logit | 0.0232 | [0.0204, 0.0260] | market better |
| all | poisson | 0.0200 | [0.0175, 0.0227] | market better |
| all | dixon_coles | 0.0201 | [0.0174, 0.0227] | market better |
| all | dc_calibrated | 0.0193 | [0.0166, 0.0220] | market better |
| all | ensemble_indep | 0.0171 | [0.0147, 0.0196] | market better |
| all | blend_market | 0.0006 | [-0.0001, 0.0013] | no clear difference |
| discovery | base_rates | 0.1115 | [0.1017, 0.1216] | market better |
| discovery | elo_logit | 0.0214 | [0.0171, 0.0260] | market better |
| discovery | poisson | 0.0194 | [0.0153, 0.0236] | market better |
| discovery | dixon_coles | 0.0203 | [0.0162, 0.0244] | market better |
| discovery | dc_calibrated | 0.0180 | [0.0139, 0.0223] | market better |
| discovery | ensemble_indep | 0.0168 | [0.0129, 0.0208] | market better |
| discovery | blend_market | 0.0011 | [-0.0002, 0.0024] | no clear difference |
| holdout | base_rates | 0.1091 | [0.1010, 0.1173] | market better |
| holdout | elo_logit | 0.0244 | [0.0207, 0.0281] | market better |
| holdout | poisson | 0.0205 | [0.0171, 0.0237] | market better |
| holdout | dixon_coles | 0.0199 | [0.0164, 0.0233] | market better |
| holdout | dc_calibrated | 0.0201 | [0.0166, 0.0234] | market better |
| holdout | ensemble_indep | 0.0173 | [0.0142, 0.0204] | market better |
| holdout | blend_market | 0.0002 | [-0.0005, 0.0010] | no clear difference |

### Paper bets (stake 1 when p × Pinnacle pre-match odds − 1 ≥ 0.05)

| model | period | bets | ROI | ROI CI | hit rate | CLV |
|---|---|---|---|---|---|---|
| base_rates | all | 24601 | -7.4% | [-9.8%, -4.8%] | 21.4% | -5.3% |
| base_rates | discovery | 9927 | -6.9% | [-10.6%, -3.0%] | 21.5% | -4.7% |
| base_rates | holdout | 14674 | -7.7% | [-10.7%, -4.5%] | 21.4% | -5.8% |
| elo_logit | all | 18730 | -8.3% | [-10.7%, -5.8%] | 26.6% | -4.4% |
| elo_logit | discovery | 7607 | -8.7% | [-12.8%, -4.4%] | 26.0% | -4.1% |
| elo_logit | holdout | 11123 | -8.0% | [-11.2%, -4.8%] | 27.1% | -4.7% |
| poisson | all | 16970 | -8.5% | [-11.2%, -5.7%] | 27.3% | -4.5% |
| poisson | discovery | 7078 | -7.7% | [-11.8%, -3.6%] | 27.4% | -3.5% |
| poisson | holdout | 9892 | -9.1% | [-12.5%, -5.3%] | 27.2% | -5.2% |
| dixon_coles | all | 17481 | -7.7% | [-10.5%, -5.1%] | 26.7% | -4.4% |
| dixon_coles | discovery | 7276 | -7.0% | [-10.9%, -3.3%] | 27.1% | -3.5% |
| dixon_coles | holdout | 10205 | -8.3% | [-11.6%, -4.8%] | 26.5% | -5.0% |
| dc_calibrated | all | 18000 | -6.4% | [-9.1%, -3.6%] | 25.5% | -4.6% |
| dc_calibrated | discovery | 7330 | -3.2% | [-7.3%, +0.9%] | 26.6% | -3.8% |
| dc_calibrated | holdout | 10670 | -8.5% | [-12.0%, -4.8%] | 24.7% | -5.2% |
| ensemble_indep | all | 17037 | -8.2% | [-11.0%, -5.4%] | 25.9% | -4.6% |
| ensemble_indep | discovery | 7030 | -5.1% | [-9.3%, -0.7%] | 26.7% | -3.8% |
| ensemble_indep | holdout | 10007 | -10.3% | [-13.8%, -6.7%] | 25.3% | -5.1% |
| blend_market | all | 3161 | +0.5% | [-6.4%, +7.4%] | 24.3% | -3.4% |
| blend_market | discovery | 2182 | -2.7% | [-11.1%, +6.3%] | 22.9% | -3.4% |
| blend_market | holdout | 979 | +7.8% | [-2.9%, +18.9%] | 27.5% | -3.4% |

### Calibration (ECE per outcome, 10 quantile bins)

| model | H | D | A |
|---|---|---|---|
| base_rates | 0.0246 | 0.0193 | 0.0423 |
| elo_logit | 0.0258 | 0.0118 | 0.0365 |
| poisson | 0.0117 | 0.0176 | 0.0138 |
| dixon_coles | 0.0135 | 0.0122 | 0.0110 |
| market_close | 0.0060 | 0.0088 | 0.0083 |
| market_pre | 0.0101 | 0.0045 | 0.0080 |
| dc_calibrated | 0.0087 | 0.0083 | 0.0099 |
| ensemble_indep | 0.0055 | 0.0061 | 0.0096 |
| blend_market | 0.0103 | 0.0069 | 0.0091 |

Multiple testing: 59 tests, Benjamini–Hochberg; 53 with q < 0.05.

## Interpretation

* In the holdout period the Pinnacle closing line was more accurate than: base_rates, elo_logit, poisson, dixon_coles, dc_calibrated, ensemble_indep, blend_market. These models do not beat the market benchmark.
* Disagreeing with the market produced losing paper bets with CIs entirely below zero: base_rates (-7.7%), elo_logit (-8.0%), poisson (-9.1%), dixon_coles (-8.3%), dc_calibrated (-8.5%), ensemble_indep (-10.3%). Disagreement with bookmakers is not evidence of value here.
* A backtest on historical prices cannot show what prices were actually available or for what stake.
