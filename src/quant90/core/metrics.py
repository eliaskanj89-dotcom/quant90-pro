"""Probability scoring rules, calibration and bootstrap confidence intervals."""
from __future__ import annotations

import numpy as np
import pandas as pd

EPS = 1e-12


def one_hot(y: np.ndarray, k: int = 3) -> np.ndarray:
    out = np.zeros((len(y), k))
    out[np.arange(len(y)), y] = 1.0
    return out


def log_loss(P: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Per-row multiclass log loss."""
    return -np.log(np.clip(P[np.arange(len(y)), y], EPS, 1.0))


def brier(P: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Per-row multiclass Brier score (sum over classes)."""
    return ((P - one_hot(y, P.shape[1])) ** 2).sum(axis=1)


def rps(P: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Per-row ranked probability score for ordered outcomes (H, D, A)."""
    cp = np.cumsum(P, axis=1)[:, :-1]
    co = np.cumsum(one_hot(y, P.shape[1]), axis=1)[:, :-1]
    return ((cp - co) ** 2).sum(axis=1) / (P.shape[1] - 1)


def ece(p: np.ndarray, outcome: np.ndarray, bins: int = 10) -> tuple[float, pd.DataFrame]:
    """Expected calibration error over quantile bins of a binary forecast."""
    df = pd.DataFrame({"p": p, "o": outcome})
    df["bin"] = pd.qcut(df.p, bins, labels=False, duplicates="drop")
    df["bin"] = df["bin"].fillna(0)  # constant forecasts collapse to one bin
    tab = df.groupby("bin").agg(mean_p=("p", "mean"), freq=("o", "mean"), n=("o", "size")).reset_index()
    err = float((tab.n * (tab.mean_p - tab.freq).abs()).sum() / tab.n.sum())
    return err, tab


def cluster_bootstrap(values: np.ndarray, clusters: np.ndarray, n: int = 2000, seed: int = 20261209) -> dict:
    """Mean with a 95% CI from resampling clusters (e.g. match dates)."""
    values = np.asarray(values, float)
    codes, uniq = pd.factorize(np.asarray(clusters))
    groups = [values[codes == c] for c in range(len(uniq))]
    rng = np.random.default_rng(seed)
    stats = np.empty(n)
    for b in range(n):
        pick = rng.integers(0, len(groups), len(groups))
        stats[b] = np.concatenate([groups[j] for j in pick]).mean()
    lo, hi = np.percentile(stats, [2.5, 97.5])
    p = 2 * min((stats <= 0).mean(), (stats >= 0).mean())
    return {"mean": float(values.mean()), "ci_low": float(lo), "ci_high": float(hi),
            "p_two_sided": float(max(min(p, 1.0), 1.0 / n)), "n": int(len(values)), "clusters": int(len(uniq))}


def max_drawdown(returns: np.ndarray) -> float:
    equity = np.cumsum(returns)
    peak = np.maximum.accumulate(np.concatenate([[0.0], equity]))[1:]
    return float((peak - equity).max()) if len(equity) else 0.0
