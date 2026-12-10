"""Load matches with results and bookmaker 1X2 prices into a DataFrame for modelling."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from quant90.core.odds import devig

OUTCOME = {"H": 0, "D": 1, "A": 2}

_MATCHES = """
SELECT f.id AS fixture_id, f.competition_id AS comp, s.label AS season, f.match_date AS date,
       f.home_team_id AS home_id, f.away_team_id AS away_id, th.name AS home, ta.name AS away,
       f.fthg, f.ftag, f.neutral, f.stage
FROM fixture f JOIN season s ON s.id = f.season_id
JOIN team th ON th.id = f.home_team_id JOIN team ta ON ta.id = f.away_team_id
WHERE f.fthg IS NOT NULL AND f.ftag IS NOT NULL AND f.is_demo = 0 AND f.competition_id IN :comps
"""
_PRICES = """
SELECT p.fixture_id, p.bookmaker_id AS bm, p.phase, p.selection, p.odds_decimal
FROM price_observation p JOIN fixture f ON f.id = p.fixture_id
WHERE p.market_key = 'FT:1X2' AND p.bookmaker_id IN ('pinnacle', 'market_avg', 'bet365') AND f.competition_id IN :comps
"""
PRICE_SETS = {"pin_close": ("pinnacle", "closing"), "pin_pre": ("pinnacle", "pre_match_snapshot"),
              "avg_close": ("market_avg", "closing"), "avg_pre": ("market_avg", "pre_match_snapshot")}


def load_matches(session: Session, comps: tuple[str, ...] = ("E0", "SP1", "D1", "I1", "F1")) -> pd.DataFrame:
    from sqlalchemy import bindparam
    q = text(_MATCHES).bindparams(bindparam("comps", expanding=True))
    df = pd.DataFrame(session.execute(q, {"comps": list(comps)}).mappings().all())
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    df["y"] = np.where(df.fthg > df.ftag, 0, np.where(df.fthg == df.ftag, 1, 2))
    qp = text(_PRICES).bindparams(bindparam("comps", expanding=True))
    pr = pd.DataFrame(session.execute(qp, {"comps": list(comps)}).mappings().all())
    if not pr.empty:
        for name, (bm, phase) in PRICE_SETS.items():
            sub = pr[(pr.bm == bm) & (pr.phase == phase)].pivot_table(index="fixture_id", columns="selection",
                                                                        values="odds_decimal", aggfunc="first")
            sub = sub.reindex(columns=["H", "D", "A"]).rename(columns=lambda c: f"{name}_{c}")
            df = df.merge(sub, left_on="fixture_id", right_index=True, how="left")
    return df.sort_values(["date", "comp", "home"]).reset_index(drop=True)


def market_probs(df: pd.DataFrame, prefix: str, method: str = "power") -> np.ndarray:
    """De-vigged probabilities (N x 3); NaN rows where any price is missing."""
    cols = [f"{prefix}_{s}" for s in "HDA"]
    out = np.full((len(df), 3), np.nan)
    if not set(cols) <= set(df.columns):
        return out
    O = df[cols].to_numpy(float)
    ok = np.isfinite(O).all(axis=1) & (O > 1).all(axis=1)
    for i in np.flatnonzero(ok):
        out[i] = devig(O[i], method)
    return out
