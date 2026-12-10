import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import lab  # noqa: E402


def test_devig_power_sums_to_one_and_keeps_order():
    odds = np.array([[1.50, 4.20, 7.00], [2.90, 3.30, 2.60]])
    p = lab.devig_power(odds)
    assert np.allclose(p.sum(axis=1), 1.0)
    assert (np.argsort(p[0]) == np.argsort(1 / odds[0])).all()
    # power method takes relatively more margin off the longshot than proportional does
    prop = lab.devig_proportional(odds)
    assert p[0, 2] < prop[0, 2] and p[0, 0] > prop[0, 0]


def test_devig_no_margin_is_identity():
    odds = np.array([[2.0, 4.0, 4.0]])
    assert np.allclose(lab.devig_power(odds), [[0.5, 0.25, 0.25]])


def test_overround():
    assert lab.overround(np.array([2.0, 2.0])) == pytest.approx(0.0)
    assert lab.overround(np.array([1.9, 1.9])) == pytest.approx(2 / 1.9 - 1)


def test_logistic_fit_matches_sklearn():
    from sklearn.linear_model import LogisticRegression
    rng = np.random.default_rng(0)
    x = rng.normal(size=2000)
    y = (rng.random(2000) < 1 / (1 + np.exp(-(0.3 + 1.2 * x)))).astype(int)
    b, se = lab.logistic_fit(np.column_stack([np.ones_like(x), x]), y)
    m = LogisticRegression(C=1e9, max_iter=1000).fit(x[:, None], y)
    assert b[1] == pytest.approx(m.coef_[0, 0], rel=1e-3)
    assert b[0] == pytest.approx(m.intercept_[0], rel=1e-3)
    assert (se > 0).all()


def _toy():
    rows = [
        ("2020-01-01", "A", "B", 0, 2, 0),  # A wins
        ("2020-06-01", "B", "A", 2, 1, 0),  # B wins at home -> y=0
        ("2020-09-01", "A", "B", 1, 1, 1),  # draw
        ("2021-01-01", "A", "B", 3, 0, 0),
    ]
    df = pd.DataFrame(rows, columns=["d", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "y"])
    df["FTHG"], df["FTAG"] = [2, 2, 1, 3], [0, 1, 1, 0]
    df["date"] = pd.to_datetime(df.d)
    df["league"] = "X"
    return df


def test_h2h_uses_only_prior_matches():
    out = lab.add_h2h(_toy())
    assert out.h2h_n.tolist() == [0, 1, 2, 3]
    # match 2 (B home): previous meeting A won -> from B's (home) view -1
    assert out.h2h_home.iloc[1] == -1
    # match 4 (A home): A win, B win, draw -> +1 -1 +0 = 0
    assert out.h2h_home.iloc[3] == 0


def test_form_excludes_same_day_and_future():
    df = _toy()
    out = lab.add_form(df, windows=(1,))
    assert np.isnan(out.ppg_h1.iloc[0])
    # A's previous home game (match 1) was a win -> 3 points at match 3
    assert out.ppg_h1.iloc[2] == 3


def test_elo_is_pre_match():
    out = lab.add_elo(_toy())
    assert out.elo_diff.iloc[0] == 0  # nobody has played yet


def test_bh():
    r = lab.bh({"a": 0.001, "b": 0.02, "c": 0.5})
    assert r["a"]["significant"] and r["b"]["significant"] and not r["c"]["significant"]
