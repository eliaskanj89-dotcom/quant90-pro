"""Two-outcome validation for non-football sports.

* Market benchmark: NFL closing moneylines (nflverse), de-vigged with the power method.
* Third-party benchmark: FiveThirtyEight NBA Elo forecasts (published pre-game).
* Our baseline: a sequential Elo (fixed parameters, pre-game ratings only) whose rating gap is
  mapped to a home-win probability by a logistic fit on earlier seasons only.
Ties (NFL) are excluded from the binary scoring and counted.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sqlalchemy import select
from sqlalchemy.orm import Session

from quant90.core import metrics as M
from quant90.core.odds import devig
from quant90.storage.db import SportEvent, SportEventForecast, SportEventLine

ELO = {"american_football": dict(k=20.0, home=48.0, regress=1 / 3), "basketball": dict(k=20.0, home=100.0, regress=1 / 4),
       "baseball": dict(k=4.0, home=24.0, regress=1 / 3)}


def load_events(session: Session, sport: str, competition: str) -> pd.DataFrame:
    q = (select(SportEvent.id, SportEvent.season, SportEvent.event_date, SportEvent.home, SportEvent.away,
                SportEvent.home_score, SportEvent.away_score, SportEvent.neutral, SportEvent.stage)
         .where(SportEvent.sport == sport, SportEvent.competition == competition, SportEvent.status == "completed"))
    df = pd.DataFrame(session.execute(q).all(), columns=["id", "season", "date", "home", "away", "hs", "as_", "neutral", "stage"])
    return df.sort_values(["date", "id"]).reset_index(drop=True)


def elo_pre(df: pd.DataFrame, k: float, home: float, regress: float) -> np.ndarray:
    r: dict[str, float] = {}
    season = None
    out = np.empty(len(df))
    for i, row in enumerate(df.itertuples(index=False)):
        if row.season != season:
            for t in r:
                r[t] = 1500 + (1 - regress) * (r[t] - 1500)
            season = row.season
        rh, ra = r.get(row.home, 1500.0), r.get(row.away, 1500.0)
        ha = 0.0 if row.neutral else home
        out[i] = rh + ha - ra
        exp = 1 / (1 + 10 ** (-(rh + ha - ra) / 400))
        s = 1.0 if row.hs > row.as_ else (0.5 if row.hs == row.as_ else 0.0)
        mult = np.log(abs(row.hs - row.as_) + 1) + 1 if row.hs != row.as_ else 1.0
        d = k * mult * (s - exp)
        r[row.home], r[row.away] = rh + d, ra - d
    return out


def _binary_scores(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p)), (p - y) ** 2


def evaluate_sport(session: Session, sport: str, competition: str, first_test_season: str) -> dict:
    df = load_events(session, sport, competition)
    if df.empty:
        return {"error": f"no completed {competition} events stored"}
    df["elo_diff"] = elo_pre(df, **ELO[sport])
    ties = int((df.hs == df.as_).sum())
    df = df[df.hs != df.as_].reset_index(drop=True)
    df["y"] = (df.hs > df.as_).astype(int)
    # market / third-party probabilities
    scope = (SportEvent.sport == sport, SportEvent.competition == competition)
    ml = pd.DataFrame(session.execute(select(SportEventLine.event_id, SportEventLine.selection, SportEventLine.odds_decimal)
                                      .join(SportEvent, SportEvent.id == SportEventLine.event_id)
                                      .where(SportEventLine.market == "moneyline", SportEventLine.phase == "closing", *scope)).all(),
                      columns=["id", "sel", "odds"])
    if not ml.empty:
        w = ml.pivot_table(index="id", columns="sel", values="odds", aggfunc="first").dropna()
        w["p_market"] = [devig([h, a], "power")[0] for h, a in zip(w["home"], w["away"])]
        df = df.merge(w[["p_market"]], left_on="id", right_index=True, how="left")
    fc = pd.DataFrame(session.execute(select(SportEventForecast.event_id, SportEventForecast.prob_home)
                                      .join(SportEvent, SportEvent.id == SportEventForecast.event_id).where(*scope)).all(),
                      columns=["id", "p_538"])
    if not fc.empty:
        df = df.merge(fc, on="id", how="left")
    # Elo -> probability, logistic fitted on earlier seasons only
    seasons = sorted(df.season.unique())
    df["p_elo"] = np.nan
    for s in [x for x in seasons if x >= first_test_season]:
        tr, te = df.season < s, df.season == s
        if tr.sum() < 500:
            continue
        m = LogisticRegression(max_iter=1000).fit(df.loc[tr, ["elo_diff"]] / 100, df.loc[tr, "y"])
        df.loc[te, "p_elo"] = m.predict_proba(df.loc[te, ["elo_diff"]] / 100)[:, 1]
    cols = [c for c in ("p_elo", "p_market", "p_538") if c in df and df[c].notna().any()]
    test = df[(df.season >= first_test_season)].dropna(subset=cols)
    y = test.y.to_numpy()
    res = {"sport": sport, "competition": competition, "test_seasons": f"{test.season.min()}–{test.season.max()}",
           "n": int(len(test)), "ties_excluded": ties, "home_win_rate": float(y.mean()), "models": {}}
    for c in cols:
        ll, br = _binary_scores(test[c].to_numpy(), y)
        err, tab = M.ece(test[c].to_numpy(), y)
        res["models"][c] = {"log_loss": float(ll.mean()), "brier": float(br.mean()), "ece": err,
                            "calibration": tab.round(4).to_dict("records")}
    ref = "p_market" if "p_market" in cols else ("p_538" if "p_538" in cols else None)
    if ref and "p_elo" in cols:
        d = _binary_scores(test.p_elo.to_numpy(), y)[0] - _binary_scores(test[ref].to_numpy(), y)[0]
        b = M.cluster_bootstrap(d, test.date.astype(str).to_numpy(), n=1000)
        res["elo_minus_reference"] = {"reference": ref, "log_loss_diff": b["mean"], "ci": [b["ci_low"], b["ci_high"]],
                                      "verdict": "reference better" if b["ci_low"] > 0 else
                                                 ("elo better" if b["ci_high"] < 0 else "no clear difference")}
    return res
