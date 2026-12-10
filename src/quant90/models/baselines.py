"""Independent baseline models. None of them sees bookmaker prices.

Every model follows the same contract:
    fit(train)  -> self      train: rows strictly before the prediction cutoff
    predict(test) -> (N, 3)  probabilities for home / draw / away, NaN where the model abstains
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression


class BaseRates:
    """Per-competition home/draw/away frequencies from the training window."""
    name, version, family = "base_rates", "1", "independent"

    def fit(self, train: pd.DataFrame):
        self.rates = {c: np.bincount(g.y, minlength=3) / len(g) for c, g in train.groupby("comp")}
        self.all = np.bincount(train.y, minlength=3) / len(train)
        return self

    def predict(self, test: pd.DataFrame) -> np.ndarray:
        return np.vstack([self.rates.get(c, self.all) for c in test.comp])


def elo_history(df: pd.DataFrame, k: float = 20.0, home_adv: float = 60.0, start: float = 1400.0,
                season_regress: float = 0.2, reset_after_days: int = 200, return_state: bool = False):
    """Sequential Elo over all matches. Returns the PRE-match ratings for every row, so a row's
    rating only depends on earlier results (no leakage). Parameters are fixed in advance, not tuned."""
    rating: dict[tuple[str, str], float] = {}
    last_seen: dict[tuple[str, str], pd.Timestamp] = {}
    last_season: dict[str, str] = {}
    pre_h = np.empty(len(df))
    pre_a = np.empty(len(df))
    for i, r in enumerate(df.itertuples(index=False)):
        comp = r.comp
        if last_season.get(comp) != r.season:  # new season: regress the competition toward its mean
            ks = [kk for kk in rating if kk[0] == comp]
            if ks:
                mean = np.mean([rating[kk] for kk in ks])
                for kk in ks:
                    rating[kk] = rating[kk] + season_regress * (mean - rating[kk])
            last_season[comp] = r.season
        kh, ka = (comp, r.home_id), (comp, r.away_id)
        for kk in (kh, ka):
            if kk not in rating or (r.date - last_seen[kk]).days > reset_after_days:
                rating[kk] = min(rating.get(kk, start), start)
        rh, ra = rating[kh], rating[ka]
        pre_h[i], pre_a[i] = rh, ra
        ha = 0.0 if getattr(r, "neutral", False) else home_adv
        exp_h = 1.0 / (1.0 + 10 ** ((ra - rh - ha) / 400.0))
        s = 1.0 if r.fthg > r.ftag else (0.5 if r.fthg == r.ftag else 0.0)
        gd = abs(int(r.fthg) - int(r.ftag))
        g = 1.0 if gd <= 1 else (1.5 if gd == 2 else (11 + gd) / 8)
        delta = k * g * (s - exp_h)
        rating[kh], rating[ka] = rh + delta, ra - delta
        last_seen[kh] = last_seen[ka] = r.date
    frame = pd.DataFrame({"elo_home": pre_h, "elo_away": pre_a}, index=df.index)
    return (frame, dict(rating)) if return_state else frame


class EloLogit:
    """Pre-match Elo difference mapped to H/D/A with a multinomial logistic fit on the training window.
    Requires columns elo_home / elo_away (from elo_history over the full table)."""
    name, version, family = "elo_logit", "1", "independent"

    def fit(self, train: pd.DataFrame):
        x = ((train.elo_home - train.elo_away) / 100.0).to_numpy()[:, None]
        self.m = LogisticRegression(max_iter=1000).fit(x, train.y)
        return self

    def predict(self, test: pd.DataFrame) -> np.ndarray:
        x = ((test.elo_home - test.elo_away) / 100.0).to_numpy()[:, None]
        P = np.zeros((len(test), 3))
        P[:, self.m.classes_] = self.m.predict_proba(x)
        return P
