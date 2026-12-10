import numpy as np
import pytest

from quant90.core import metrics as M


def test_scores_perfect_and_uniform():
    y = np.array([0, 1, 2])
    perfect = np.eye(3)
    assert M.log_loss(perfect, y).mean() == pytest.approx(0, abs=1e-9)
    assert M.brier(perfect, y).sum() == 0 and M.rps(perfect, y).sum() == 0
    uni = np.full((3, 3), 1 / 3)
    assert M.log_loss(uni, y).mean() == pytest.approx(np.log(3))
    assert M.brier(uni, y)[0] == pytest.approx(2 / 3)


def test_rps_is_ordinal():
    y = np.array([0])
    near = np.array([[0.0, 1.0, 0.0]])
    far = np.array([[0.0, 0.0, 1.0]])
    assert M.rps(near, y)[0] < M.rps(far, y)[0]


def test_ece_calibrated_forecast_is_small():
    rng = np.random.default_rng(1)
    p = rng.uniform(0.05, 0.95, 20000)
    o = (rng.uniform(size=p.size) < p).astype(int)
    err, tab = M.ece(p, o)
    assert err < 0.02 and len(tab) == 10


def test_cluster_bootstrap_ci_contains_mean_and_detects_signal():
    rng = np.random.default_rng(2)
    v = rng.normal(0.0, 1.0, 2000)
    r = M.cluster_bootstrap(v, np.repeat(np.arange(200), 10), n=500)
    assert r["ci_low"] <= r["mean"] <= r["ci_high"] and r["clusters"] == 200
    r2 = M.cluster_bootstrap(v + 1.0, np.repeat(np.arange(200), 10), n=500)
    assert r2["ci_low"] > 0 and r2["p_two_sided"] < 0.01


def test_max_drawdown():
    assert M.max_drawdown(np.array([1, -2, -1, 3])) == pytest.approx(3)
    assert M.max_drawdown(np.array([])) == 0.0
