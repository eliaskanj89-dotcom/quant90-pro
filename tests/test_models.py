"""Model tests on simulated leagues (synthetic test data, generated in the test, never stored)."""
import numpy as np
import pandas as pd
import pytest

from quant90.backtest.walkforward import Config, bh, evaluate, run_predictions
from quant90.models.baselines import BaseRates, EloLogit, elo_history
from quant90.models.dixon_coles import DixonColes, matrix_markets


def simulate(n_teams=12, seasons=3, seed=7, home=0.3):
    rng = np.random.default_rng(seed)
    att = rng.normal(0, 0.35, n_teams)
    att -= att.mean()
    dfn = rng.normal(0, 0.25, n_teams)
    rows = []
    day = pd.Timestamp("2015-08-01")
    for s in range(seasons):
        for h in range(n_teams):
            for a in range(n_teams):
                if h == a:
                    continue
                lam, mu = np.exp(att[h] + dfn[a] + home), np.exp(att[a] + dfn[h])
                rows.append(dict(fixture_id=f"{s}-{h}-{a}", comp="X", season=f"{2015 + s}/{(16 + s) % 100:02d}",
                                 date=day + pd.Timedelta(days=int(rng.integers(0, 280)) + 365 * s), home_id=f"t{h}",
                                 away_id=f"t{a}", fthg=rng.poisson(lam), ftag=rng.poisson(mu), neutral=False))
    df = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    df["y"] = np.where(df.fthg > df.ftag, 0, np.where(df.fthg == df.ftag, 1, 2))
    return df, att, home


def test_dixon_coles_recovers_parameters():
    df, att, home = simulate(seasons=8, seed=4)
    m = DixonColes(xi=0.0, window_days=5000).fit(df)
    p = m.params["X"]
    est = np.array([p["att"][p["teams"][f"t{i}"]] for i in range(len(att))])
    assert np.corrcoef(est, att)[0, 1] > 0.9
    assert abs(p["home"] - home) < 0.1 and p["converged"]
    P = m.predict(df.head(50))
    assert np.allclose(P.sum(axis=1), 1.0)


def test_matrix_markets_consistent():
    m = DixonColes()
    M = m.score_matrix(1.5, 1.1, -0.05)
    mk = matrix_markets(M)
    assert mk["home"] + mk["draw"] + mk["away"] == pytest.approx(1.0)
    assert mk["over_2_5"] + mk["under_2_5"] == pytest.approx(1.0)
    assert mk["exp_home_goals"] == pytest.approx(1.5, abs=0.05)


def test_dixon_coles_abstains_for_unknown_team():
    df, *_ = simulate(seasons=1)
    m = DixonColes(window_days=5000).fit(df)
    test = df.head(1).assign(home_id="newcomer")
    assert np.isnan(m.predict(test)).all()


def test_elo_is_pre_match_only():
    df, *_ = simulate(seasons=1)
    e1 = elo_history(df)
    changed = df.copy()
    changed.loc[changed.index[-1], ["fthg", "ftag"]] = [9, 0]  # alter the last result only
    e2 = elo_history(changed)
    pd.testing.assert_frame_equal(e1, e2)  # pre-match ratings cannot see that result


def test_baselines_sum_to_one():
    df, *_ = simulate(seasons=2)
    df = pd.concat([df, elo_history(df)], axis=1)
    for m in (BaseRates(), EloLogit()):
        P = m.fit(df.iloc[:200]).predict(df.iloc[200:260])
        assert np.allclose(P.sum(axis=1), 1.0)


def test_walk_forward_blocks_never_overlap_and_evaluate_runs():
    df, *_ = simulate(seasons=3)
    for c in ("pin_close", "pin_pre"):  # fair synthetic odds from base rates, for the benchmark columns only
        df[f"{c}_H"], df[f"{c}_D"], df[f"{c}_A"] = 2.2, 3.4, 3.6
    cfg = Config(comps=("X",), first_season="2015/16", test_from="2017/18", bootstrap=100,
                 models=("base_rates", "elo_logit", "dixon_coles"), stacking=False)
    out, preds, blocks = run_predictions(df, cfg)
    for b in blocks:
        assert pd.Timestamp(b["train_max_date"]) < b["as_of"]
    res = evaluate(out, preds, cfg)
    assert res["n_test_fixtures"] == len(out)
    assert set(res["vs_market"]["all"]) == {"base_rates", "elo_logit", "dixon_coles", "market_pre"}


def test_bh():
    q = bh([0.01, 0.04, 0.03, 0.5])
    assert q[0] == pytest.approx(0.04) and q[3] == pytest.approx(0.5)
    assert bh([]) == []


def test_stacking_uses_only_earlier_months():
    from quant90.models.stacking import stack
    rng = np.random.default_rng(3)
    n = 3000
    months = np.repeat(np.array([f"2020-{m:02d}" for m in range(1, 13)]), n // 12)
    p = rng.dirichlet([4, 3, 3], n)
    y = np.array([rng.choice(3, p=row) for row in p])
    preds = {"dixon_coles": p, "elo_logit": p, "market_pre": p}
    out = stack(preds, y, months)
    first = months == "2020-01"
    assert np.isnan(out["dc_calibrated"][first]).all()  # no earlier months -> abstain
    later = months == "2020-12"
    assert np.allclose(out["dc_calibrated"][later].sum(axis=1), 1.0)
    # changing December outcomes must not change December predictions
    y2 = y.copy()
    y2[later] = (y2[later] + 1) % 3
    assert np.allclose(stack(preds, y2, months)["dc_calibrated"][later], out["dc_calibrated"][later])
