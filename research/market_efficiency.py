"""Market efficiency, calibration and odds-movement checks on stored football prices (Football-Data.co.uk).

Run:  PYTHONPATH=src python research/market_efficiency.py [--out docs/results/market-efficiency.md]
Descriptive research only. Every test is pre-stated here, results are reported whichever way they come out.
"""
from __future__ import annotations

import argparse
from datetime import date

import numpy as np
import pandas as pd

from quant90.models.data import load_matches, market_probs
from quant90.cli import _session

rng = np.random.default_rng(7)


def ll(p, y):
    return -np.log(np.clip(p[np.arange(len(y)), y], 1e-12, None))


def boot_mean(d, n=2000):
    m = np.array([d[rng.integers(0, len(d), len(d))].mean() for _ in range(n)])
    return float(d.mean()), float(np.quantile(m, 0.025)), float(np.quantile(m, 0.975))


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    a = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - a) / d, (c + a) / d)


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def logistic_fit(X, y, iters=30):
    X = np.column_stack([np.ones(len(X)), X])
    b = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ b))
        W = p * (1 - p)
        H = X.T @ (X * W[:, None]) + 1e-9 * np.eye(len(b))
        b = b + np.linalg.solve(H, X.T @ (y - p))
    cov = np.linalg.inv(H)
    return b, np.sqrt(np.diag(cov))


def main(out: str | None) -> str:
    with _session() as s:
        df = load_matches(s)
    L = []
    pre, close = market_probs(df, "avg_pre"), market_probs(df, "avg_close")
    pin_close, pin_pre = market_probs(df, "pin_close"), market_probs(df, "pin_pre")
    y = df.y.to_numpy()
    L += [f"# Market efficiency, calibration and odds movement ({date.today()})", "",
          "Data: Football-Data.co.uk top-five leagues stored in this database. Prices have no capture timestamps: `pre_match_snapshot` and `closing` are the file's own labels, so *movement* below means snapshot-to-close and nothing finer.",
          "Method: de-vigged with the power method. 95% intervals are bootstrap percentiles (2,000 resamples). Results are shown whichever way they came out.", ""]
    # 1 closing vs earlier price
    L += ["## 1. Does the price get more accurate as kick-off approaches?", "", "| Prices | Matches | Mean log-loss (earlier) | Mean log-loss (closing) | Closing minus earlier (95% interval) |", "|---|---|---|---|---|"]
    for name, a, b in (("Market average", pre, close), ("Pinnacle", pin_pre, pin_close)):
        ok = np.isfinite(a).all(1) & np.isfinite(b).all(1)
        if ok.sum() < 500:
            L.append(f"| {name} | {int(ok.sum())} | not enough | | |"); continue
        d = ll(b[ok], y[ok]) - ll(a[ok], y[ok])
        m, lo, hi = boot_mean(d)
        L.append(f"| {name} | {int(ok.sum()):,} | {ll(a[ok], y[ok]).mean():.4f} | {ll(b[ok], y[ok]).mean():.4f} | {m:+.4f} ({lo:+.4f} to {hi:+.4f}) |")
    L += ["", "A negative number means the closing price is the more accurate one. That is what an efficient market predicts: new information is absorbed into the price.", ""]
    # 2 calibration of the closing price
    use = pin_close if np.isfinite(pin_close).all(1).sum() > 2000 else close
    ok = np.isfinite(use).all(1)
    L += ["## 2. Is the closing price calibrated? (favourite-longshot check)", ""]
    for k, nm in enumerate(("Home win", "Draw", "Away win")):
        p, o = use[ok, k], (y[ok] == k).astype(float)
        b, se = logistic_fit(logit(p)[:, None], o)
        L.append(f"- {nm}: recalibration slope {b[1]:.3f} (standard error {se[1]:.3f}; 1.000 means perfectly calibrated), intercept {b[0]:+.3f}. n={int(ok.sum()):,}")
    L += ["", "| Implied probability bin | Matches | Predicted | Observed | 95% interval for observed |", "|---|---|---|---|---|"]
    p_all, o_all = use[ok].ravel(), np.concatenate([(y[ok] == k) for k in range(3)]).astype(float)
    pa = np.concatenate([use[ok][:, k] for k in range(3)])
    for lo_, hi_ in ((0, .1), (.1, .2), (.2, .3), (.3, .4), (.4, .5), (.5, .6), (.6, .7), (.7, .85), (.85, 1.0)):
        m = (pa >= lo_) & (pa < hi_)
        if m.sum() < 50:
            continue
        w = wilson(o_all[m].sum(), int(m.sum()))
        L.append(f"| {lo_:.2f} to {hi_:.2f} | {int(m.sum()):,} | {pa[m].mean():.3f} | {o_all[m].mean():.3f} | {w[0]:.3f} to {w[1]:.3f} |")
    L += [""]
    # 3 movement signal
    ok = np.isfinite(close).all(1) & np.isfinite(pre).all(1)
    pc, pp = close[ok, 0], pre[ok, 0]
    mv = logit(pc) - logit(pp)
    b, se = logistic_fit(np.column_stack([logit(pc), mv]), (y[ok] == 0).astype(float))
    L += ["## 3. Does snapshot-to-close movement carry information beyond the closing price?", "",
          f"Logistic model for a home win using logit(closing probability) and the movement (closing minus snapshot, in logit units), n={int(ok.sum()):,}.", "",
          f"- closing coefficient {b[1]:.3f} (se {se[1]:.3f})", f"- movement coefficient {b[2]:+.3f} (se {se[2]:.3f}, z = {b[2] / se[2]:+.2f})", "",
          "If the closing price already contains everything, the movement coefficient is about zero. A clearly non-zero value would suggest the closing price under- or over-reacts. This is a single pre-stated test on one outcome; it is not a trading rule and was not tuned.", ""]
    # 4 yearly stability of closing-market accuracy vs base rates
    df["year"] = pd.to_datetime(df.date).dt.year
    ok = np.isfinite(use).all(1)
    base = np.bincount(y[ok], minlength=3) / ok.sum()
    L += ["## 4. Closing price versus a naive base rate, by calendar year", "", "| Year | Matches | Closing log-loss | Base-rate log-loss |", "|---|---|---|---|"]
    for yr, g in df[ok].groupby("year"):
        idx = np.flatnonzero(ok)[(df.year[ok] == yr).to_numpy()]
        if len(idx) < 300:
            continue
        L.append(f"| {yr} | {len(idx):,} | {ll(use[idx], y[idx]).mean():.4f} | {ll(np.tile(base, (len(idx), 1)), y[idx]).mean():.4f} |")
    text = "\n".join(L) + "\n"
    if out:
        open(out, "w").write(text)
    return text


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    print(main(ap.parse_args().out))
