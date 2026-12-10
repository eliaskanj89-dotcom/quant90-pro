# Backtest report `2fb7967cd44f4be2804ac41f1c0d35c9`

> Research and paper-testing only. No wagers were placed and no money was involved. Past performance in a backtest does not predict future results.

Created 2026-12-10 12:58 UTC · code `a310fe3a44` · competitions E0, SP1, D1, I1, F1 · test seasons from 2014/15 · de-vig `power`

## Facts (computed)

* Test fixtures: 22246; compared on the 18973 where every model and both Pinnacle benchmarks had a probability.
* Abstentions (no probability, never filled): base_rates 0, elo_logit 0, poisson 647, dixon_coles 647, market_close 1513, market_pre 1529, dc_calibrated 1801, ensemble_indep 1801, blend_market 3268

### Accuracy: all (n = 18973)

| model | log loss | Brier | RPS |
|---|---|---|---|
| market_close | 0.9622 | 0.5713 | 0.1937 |
| market_pre | 0.9645 | 0.5729 | 0.1944 |
| blend_market | 0.9651 | 0.5732 | 0.1945 |
| ensemble_indep | 0.9818 | 0.5846 | 0.1998 |
| dc_calibrated | 0.9838 | 0.5860 | 0.2005 |
| poisson | 0.9846 | 0.5864 | 0.2005 |
| elo_logit | 0.9846 | 0.5862 | 0.2004 |
| dixon_coles | 0.9846 | 0.5864 | 0.2005 |
| base_rates | 1.0700 | 0.6472 | 0.2299 |

### Accuracy: discovery (n = 7670)

| model | log loss | Brier | RPS |
|---|---|---|---|
| market_close | 0.9520 | 0.5645 | 0.1915 |
| market_pre | 0.9542 | 0.5661 | 0.1922 |
| blend_market | 0.9554 | 0.5667 | 0.1924 |
| ensemble_indep | 0.9710 | 0.5773 | 0.1974 |
| dc_calibrated | 0.9722 | 0.5782 | 0.1977 |
| poisson | 0.9736 | 0.5790 | 0.1979 |
| elo_logit | 0.9744 | 0.5791 | 0.1982 |
| dixon_coles | 0.9745 | 0.5795 | 0.1980 |
| base_rates | 1.0625 | 0.6417 | 0.2281 |

### Accuracy: holdout (n = 11303)

| model | log loss | Brier | RPS |
|---|---|---|---|
| market_close | 0.9691 | 0.5760 | 0.1952 |
| market_pre | 0.9715 | 0.5775 | 0.1959 |
| blend_market | 0.9717 | 0.5776 | 0.1959 |
| ensemble_indep | 0.9890 | 0.5896 | 0.2014 |
| dixon_coles | 0.9914 | 0.5910 | 0.2022 |
| elo_logit | 0.9915 | 0.5911 | 0.2020 |
| dc_calibrated | 0.9916 | 0.5914 | 0.2023 |
| poisson | 0.9920 | 0.5914 | 0.2022 |
| base_rates | 1.0751 | 0.6509 | 0.2311 |

### Log loss minus Pinnacle closing (positive = worse than the market), 95% CI

| period | model | diff | CI | verdict |
|---|---|---|---|---|
| all | base_rates | 0.1079 | [0.1021, 0.1139] | market better |
| all | elo_logit | 0.0224 | [0.0196, 0.0254] | market better |
| all | poisson | 0.0224 | [0.0196, 0.0253] | market better |
| all | dixon_coles | 0.0224 | [0.0196, 0.0253] | market better |
| all | market_pre | 0.0024 | [0.0013, 0.0034] | market better |
| all | dc_calibrated | 0.0216 | [0.0188, 0.0246] | market better |
| all | ensemble_indep | 0.0196 | [0.0169, 0.0223] | market better |
| all | blend_market | 0.0030 | [0.0018, 0.0042] | market better |
| discovery | base_rates | 0.1105 | [0.1008, 0.1203] | market better |
| discovery | elo_logit | 0.0224 | [0.0180, 0.0273] | market better |
| discovery | poisson | 0.0217 | [0.0172, 0.0260] | market better |
| discovery | dixon_coles | 0.0226 | [0.0181, 0.0269] | market better |
| discovery | market_pre | 0.0023 | [0.0005, 0.0039] | market better |
| discovery | dc_calibrated | 0.0202 | [0.0156, 0.0246] | market better |
| discovery | ensemble_indep | 0.0191 | [0.0148, 0.0234] | market better |
| discovery | blend_market | 0.0034 | [0.0012, 0.0055] | market better |
| holdout | base_rates | 0.1061 | [0.0982, 0.1138] | market better |
| holdout | elo_logit | 0.0225 | [0.0189, 0.0261] | market better |
| holdout | poisson | 0.0229 | [0.0192, 0.0265] | market better |
| holdout | dixon_coles | 0.0224 | [0.0185, 0.0258] | market better |
| holdout | market_pre | 0.0024 | [0.0010, 0.0039] | market better |
| holdout | dc_calibrated | 0.0226 | [0.0189, 0.0260] | market better |
| holdout | ensemble_indep | 0.0200 | [0.0165, 0.0232] | market better |
| holdout | blend_market | 0.0027 | [0.0012, 0.0043] | market better |

### Log loss minus Pinnacle pre-match snapshot (same information time as the models), 95% CI

| period | model | diff | CI | verdict |
|---|---|---|---|---|
| all | base_rates | 0.1055 | [0.0997, 0.1114] | market better |
| all | elo_logit | 0.0201 | [0.0175, 0.0226] | market better |
| all | poisson | 0.0200 | [0.0175, 0.0228] | market better |
| all | dixon_coles | 0.0201 | [0.0174, 0.0227] | market better |
| all | dc_calibrated | 0.0193 | [0.0166, 0.0220] | market better |
| all | ensemble_indep | 0.0173 | [0.0148, 0.0197] | market better |
| all | blend_market | 0.0006 | [-0.0001, 0.0014] | no clear difference |
| discovery | base_rates | 0.1083 | [0.0987, 0.1178] | market better |
| discovery | elo_logit | 0.0201 | [0.0160, 0.0246] | market better |
| discovery | poisson | 0.0194 | [0.0153, 0.0235] | market better |
| discovery | dixon_coles | 0.0203 | [0.0162, 0.0244] | market better |
| discovery | dc_calibrated | 0.0179 | [0.0138, 0.0222] | market better |
| discovery | ensemble_indep | 0.0168 | [0.0128, 0.0208] | market better |
| discovery | blend_market | 0.0012 | [-0.0001, 0.0025] | no clear difference |
| holdout | base_rates | 0.1037 | [0.0959, 0.1113] | market better |
| holdout | elo_logit | 0.0201 | [0.0168, 0.0233] | market better |
| holdout | poisson | 0.0205 | [0.0171, 0.0237] | market better |
| holdout | dixon_coles | 0.0199 | [0.0164, 0.0233] | market better |
| holdout | dc_calibrated | 0.0201 | [0.0166, 0.0234] | market better |
| holdout | ensemble_indep | 0.0176 | [0.0144, 0.0206] | market better |
| holdout | blend_market | 0.0002 | [-0.0005, 0.0010] | no clear difference |

### Paper bets (stake 1 when p × Pinnacle pre-match odds − 1 ≥ 0.05)

| model | period | bets | ROI | ROI CI | hit rate | CLV |
|---|---|---|---|---|---|---|
| base_rates | all | 23694 | -7.9% | [-10.4%, -5.6%] | 20.9% | -5.6% |
| base_rates | discovery | 9601 | -7.4% | [-11.4%, -3.4%] | 21.0% | -4.8% |
| base_rates | holdout | 14093 | -8.3% | [-11.5%, -5.0%] | 20.8% | -6.1% |
| elo_logit | all | 16810 | -8.4% | [-11.1%, -5.9%] | 27.7% | -4.6% |
| elo_logit | discovery | 6888 | -6.9% | [-11.1%, -2.6%] | 28.3% | -3.9% |
| elo_logit | holdout | 9922 | -9.5% | [-12.8%, -6.2%] | 27.3% | -5.0% |
| poisson | all | 16968 | -8.4% | [-11.2%, -5.7%] | 27.3% | -4.5% |
| poisson | discovery | 7076 | -7.6% | [-11.7%, -3.5%] | 27.5% | -3.5% |
| poisson | holdout | 9892 | -9.1% | [-12.5%, -5.3%] | 27.2% | -5.2% |
| dixon_coles | all | 17483 | -7.7% | [-10.4%, -5.1%] | 26.7% | -4.4% |
| dixon_coles | discovery | 7278 | -7.0% | [-11.0%, -3.2%] | 27.1% | -3.5% |
| dixon_coles | holdout | 10205 | -8.3% | [-11.6%, -4.8%] | 26.5% | -5.0% |
| dc_calibrated | all | 17982 | -6.1% | [-8.8%, -3.2%] | 25.5% | -4.7% |
| dc_calibrated | discovery | 7309 | -2.6% | [-7.0%, +1.5%] | 26.6% | -3.8% |
| dc_calibrated | holdout | 10673 | -8.5% | [-12.0%, -4.8%] | 24.7% | -5.3% |
| ensemble_indep | all | 16932 | -8.0% | [-10.7%, -5.3%] | 26.0% | -4.6% |
| ensemble_indep | discovery | 6933 | -4.7% | [-9.3%, -0.1%] | 27.4% | -3.8% |
| ensemble_indep | holdout | 9999 | -10.3% | [-13.9%, -6.6%] | 25.0% | -5.1% |
| blend_market | all | 3297 | -0.8% | [-7.2%, +6.2%] | 23.9% | -3.4% |
| blend_market | discovery | 2312 | -4.4% | [-12.1%, +4.0%] | 22.3% | -3.3% |
| blend_market | holdout | 985 | +7.6% | [-3.5%, +18.6%] | 27.6% | -3.5% |

### Calibration (ECE per outcome, 10 quantile bins)

| model | H | D | A |
|---|---|---|---|
| base_rates | 0.0099 | 0.0095 | 0.0100 |
| elo_logit | 0.0143 | 0.0115 | 0.0109 |
| poisson | 0.0119 | 0.0176 | 0.0138 |
| dixon_coles | 0.0135 | 0.0120 | 0.0112 |
| market_close | 0.0060 | 0.0088 | 0.0083 |
| market_pre | 0.0101 | 0.0045 | 0.0080 |
| dc_calibrated | 0.0077 | 0.0087 | 0.0097 |
| ensemble_indep | 0.0058 | 0.0067 | 0.0091 |
| blend_market | 0.0104 | 0.0077 | 0.0090 |

Multiple testing: 59 tests, Benjamini–Hochberg; 53 with q < 0.05.

## Interpretation

* In the holdout period the Pinnacle closing line was more accurate than: base_rates, elo_logit, poisson, dixon_coles, dc_calibrated, ensemble_indep, blend_market. These models do not beat the market benchmark.
* Disagreeing with the market produced losing paper bets with CIs entirely below zero: base_rates (-8.3%), elo_logit (-9.5%), poisson (-9.1%), dixon_coles (-8.3%), dc_calibrated (-8.5%), ensemble_indep (-10.3%). Disagreement with bookmakers is not evidence of value here.
* A backtest on historical prices cannot show what prices were actually available or for what stake.
