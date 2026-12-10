# Market efficiency, calibration and odds movement (2026-12-10)

Data: Football-Data.co.uk top-five leagues stored in this database. Prices have no capture timestamps: `pre_match_snapshot` and `closing` are the file's own labels, so *movement* below means snapshot-to-close and nothing finer.
Method: de-vigged with the power method. 95% intervals are bootstrap percentiles (2,000 resamples). Results are shown whichever way they came out.

## 1. Does the price get more accurate as kick-off approaches?

| Prices | Matches | Mean log-loss (earlier) | Mean log-loss (closing) | Closing minus earlier (95% interval) |
|---|---|---|---|---|
| Market average | 12,458 | 0.9726 | 0.9702 | -0.0024 (-0.0037 to -0.0012) |
| Pinnacle | 24,359 | 0.9653 | 0.9627 | -0.0025 (-0.0035 to -0.0016) |

A negative number means the closing price is the more accurate one. That is what an efficient market predicts: new information is absorbed into the price.

## 2. Is the closing price calibrated? (favourite-longshot check)

- Home win: recalibration slope 1.023 (standard error 0.018; 1.000 means perfectly calibrated), intercept -0.014. n=24,383
- Draw: recalibration slope 1.077 (standard error 0.051; 1.000 means perfectly calibrated), intercept +0.096. n=24,383
- Away win: recalibration slope 1.041 (standard error 0.019; 1.000 means perfectly calibrated), intercept +0.037. n=24,383

| Implied probability bin | Matches | Predicted | Observed | 95% interval for observed |
|---|---|---|---|---|
| 0.00 to 0.10 | 3,571 | 0.069 | 0.069 | 0.061 to 0.078 |
| 0.10 to 0.20 | 11,116 | 0.156 | 0.153 | 0.147 to 0.160 |
| 0.20 to 0.30 | 25,927 | 0.258 | 0.257 | 0.252 to 0.262 |
| 0.30 to 0.40 | 12,244 | 0.339 | 0.337 | 0.328 to 0.345 |
| 0.40 to 0.50 | 7,716 | 0.447 | 0.451 | 0.440 to 0.463 |
| 0.50 to 0.60 | 5,355 | 0.549 | 0.549 | 0.536 to 0.563 |
| 0.60 to 0.70 | 3,577 | 0.647 | 0.651 | 0.635 to 0.667 |
| 0.70 to 0.85 | 3,062 | 0.764 | 0.780 | 0.765 to 0.794 |
| 0.85 to 1.00 | 581 | 0.887 | 0.878 | 0.849 to 0.902 |

## 3. Does snapshot-to-close movement carry information beyond the closing price?

Logistic model for a home win using logit(closing probability) and the movement (closing minus snapshot, in logit units), n=12,458.

- closing coefficient 1.032 (se 0.026)
- movement coefficient -0.032 (se 0.149, z = -0.21)

If the closing price already contains everything, the movement coefficient is about zero. A clearly non-zero value would suggest the closing price under- or over-reacts. This is a single pre-stated test on one outcome; it is not a trading rule and was not tuned.

## 4. Closing price versus a naive base rate, by calendar year

| Year | Matches | Closing log-loss | Base-rate log-loss |
|---|---|---|---|
| 2012 | 891 | 0.9776 | 1.0632 |
| 2013 | 1,804 | 0.9500 | 1.0668 |
| 2014 | 1,806 | 0.9663 | 1.0643 |
| 2015 | 1,846 | 0.9819 | 1.0690 |
| 2016 | 1,812 | 0.9545 | 1.0571 |
| 2017 | 1,877 | 0.9244 | 1.0593 |
| 2018 | 1,808 | 0.9574 | 1.0709 |
| 2019 | 1,822 | 0.9711 | 1.0629 |
| 2020 | 1,570 | 0.9820 | 1.0881 |
| 2021 | 1,988 | 0.9655 | 1.0783 |
| 2022 | 1,690 | 0.9652 | 1.0703 |
| 2023 | 1,919 | 0.9700 | 1.0631 |
| 2024 | 1,718 | 0.9589 | 1.0816 |
| 2025 | 1,735 | 0.9605 | 1.0723 |
