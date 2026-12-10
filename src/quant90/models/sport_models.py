"""Sport-specific models for QUANT90 GLOBAL. Every feature uses only games completed before the event.

* NFL: Elo + rolling offensive/defensive EPA per play (nflverse team stats), logistic model refitted
  each test season on earlier seasons only; benchmarked against the de-vigged closing moneyline.
* Tennis: surface-aware Elo (overall Elo blended with surface Elo) and a serve/return model
  (rolling share of service and return points won), evaluated on Match Charting Project matches.
  No free licensed tennis odds exist, so the benchmark is statistical (overall Elo, 50/50).

Success rate (NFL) needs play-by-play; it is not in the team-stat files and is reported as unavailable.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sqlalchemy import select
from sqlalchemy.orm import Session

from quant90.backtest.multisport_eval import ELO, _binary_scores, elo_pre, load_events
from quant90.core import metrics as M
from quant90.core.odds import devig
from quant90.storage.db import SportEvent, SportEventLine, SportEventStat


def _compare(test: pd.DataFrame, cols: list[str], ref: str, y: np.ndarray) -> dict:
    out = {"models": {}}
    for c in cols:
        ll, br = _binary_scores(test[c].to_numpy(), y)
        err, _ = M.ece(test[c].to_numpy(), y)
        out["models"][c] = {"log_loss": float(ll.mean()), "brier": float(br.mean()), "ece": err}
    for c in cols:
        if c == ref:
            continue
        d = _binary_scores(test[c].to_numpy(), y)[0] - _binary_scores(test[ref].to_numpy(), y)[0]
        b = M.cluster_bootstrap(d, test.date.astype(str).to_numpy(), n=1000)
        out[f"{c}_minus_{ref}"] = {"log_loss_diff": b["mean"], "ci": [b["ci_low"], b["ci_high"]],
                                   "verdict": f"{ref} better" if b["ci_low"] > 0 else
                                              (f"{c} better" if b["ci_high"] < 0 else "no clear difference")}
    return out


# ------------------------------------------------------------------------------ NFL
def nfl_epa_features(session: Session, df: pd.DataFrame, halflife_games: float = 8.0) -> pd.DataFrame:
    """Pre-game exponentially weighted offensive EPA/play and defensive EPA/play allowed for each team."""
    st = pd.DataFrame(session.execute(
        select(SportEventStat.event_id, SportEventStat.entity, SportEventStat.stat, SportEventStat.value)
        .join(SportEvent, SportEvent.id == SportEventStat.event_id)
        .where(SportEvent.competition == "NFL", SportEventStat.stat.in_(
            ["passing_epa", "rushing_epa", "attempts", "carries", "sacks_suffered"]))).all(),
        columns=["id", "team", "stat", "v"])
    if st.empty:
        return df.assign(epa_off_diff=np.nan, epa_def_diff=np.nan)
    w = st.pivot_table(index=["id", "team"], columns="stat", values="v", aggfunc="first").reset_index()
    plays = w[["attempts", "carries", "sacks_suffered"]].fillna(0).sum(axis=1).replace(0, np.nan)
    w["epa_pp"] = (w["passing_epa"].fillna(0) + w["rushing_epa"].fillna(0)) / plays
    per_game = {(r.id, r.team): r.epa_pp for r in w.itertuples()}
    alpha = 1 - 0.5 ** (1 / halflife_games)
    off: dict[str, float] = {}
    dfn: dict[str, float] = {}
    feats = np.full((len(df), 2), np.nan)
    for i, r in enumerate(df.itertuples(index=False)):
        h, a = r.home, r.away
        if h in off and a in off:
            feats[i] = [off[h] - off[a], dfn[h] - dfn[a]]
        eh, ea = per_game.get((r.id, h)), per_game.get((r.id, a))
        if eh is None or ea is None or np.isnan(eh) or np.isnan(ea):
            continue
        for t, mine, theirs in ((h, eh, ea), (a, ea, eh)):
            off[t] = mine if t not in off else (1 - alpha) * off[t] + alpha * mine
            dfn[t] = theirs if t not in dfn else (1 - alpha) * dfn[t] + alpha * theirs
    return df.assign(epa_off_diff=feats[:, 0], epa_def_diff=feats[:, 1])


def evaluate_nfl_epa(session: Session, first_test_season: str = "2015") -> dict:
    df = load_events(session, "american_football", "NFL")
    if df.empty:
        return {"error": "no NFL events stored"}
    df["elo_diff"] = elo_pre(df, **ELO["american_football"])
    df = nfl_epa_features(session, df)
    df = df[df.hs != df.as_].reset_index(drop=True)
    df["y"] = (df.hs > df.as_).astype(int)
    ml = pd.DataFrame(session.execute(select(SportEventLine.event_id, SportEventLine.selection, SportEventLine.odds_decimal)
                                      .join(SportEvent, SportEvent.id == SportEventLine.event_id)
                                      .where(SportEvent.competition == "NFL", SportEventLine.market == "moneyline",
                                             SportEventLine.phase == "closing")).all(), columns=["id", "sel", "odds"])
    w = ml.pivot_table(index="id", columns="sel", values="odds", aggfunc="first").dropna()
    w["p_market"] = [devig([h, a], "power")[0] for h, a in zip(w["home"], w["away"])]
    df = df.merge(w[["p_market"]], left_on="id", right_index=True, how="left")
    feats = {"p_elo": ["elo_diff"], "p_elo_epa": ["elo_diff", "epa_off_diff", "epa_def_diff"]}
    for c in feats:
        df[c] = np.nan
    for s in sorted(x for x in df.season.unique() if x >= first_test_season):
        tr = (df.season < s) & df.epa_off_diff.notna()
        te = (df.season == s) & df.epa_off_diff.notna()
        for c, cols in feats.items():
            X = df[cols].copy()
            X["elo_diff"] = X["elo_diff"] / 100
            m = LogisticRegression(max_iter=1000).fit(X[tr], df.loc[tr, "y"])
            df.loc[te, c] = m.predict_proba(X[te])[:, 1]
    test = df[df.season >= first_test_season].dropna(subset=["p_elo", "p_elo_epa", "p_market"])
    y = test.y.to_numpy()
    out = {"sport": "american_football", "competition": "NFL", "test_seasons": f"{test.season.min()}-{test.season.max()}",
           "n": int(len(test)), "features": "Elo + EW offensive and defensive EPA/play (half-life 8 games), prior games only",
           "success_rate": "unavailable: needs play-by-play, not in nflverse team-stat files"}
    out.update(_compare(test, ["p_elo", "p_elo_epa", "p_market"], "p_market", y))
    d = _binary_scores(test.p_elo_epa.to_numpy(), y)[0] - _binary_scores(test.p_elo.to_numpy(), y)[0]
    b = M.cluster_bootstrap(d, test.date.astype(str).to_numpy(), n=1000)
    out["epa_adds_to_elo"] = {"log_loss_diff": b["mean"], "ci": [b["ci_low"], b["ci_high"]]}
    return out


# ------------------------------------------------------------------------------ tennis
def tennis_frame(session: Session) -> pd.DataFrame:
    ev = pd.DataFrame(session.execute(select(SportEvent.id, SportEvent.event_date, SportEvent.home, SportEvent.away,
                                             SportEvent.home_score, SportEvent.away_score, SportEvent.detail,
                                             SportEvent.competition)
                                      .where(SportEvent.sport == "tennis", SportEvent.status == "completed")).all(),
                      columns=["id", "date", "p1", "p2", "s1", "s2", "detail", "tour"])
    if ev.empty:
        return ev
    ev["surface"] = [((d or {}).get("surface") or "Unknown") for d in ev.detail]
    st = pd.DataFrame(session.execute(select(SportEventStat.event_id, SportEventStat.side, SportEventStat.stat,
                                             SportEventStat.value)
                                      .join(SportEvent, SportEvent.id == SportEventStat.event_id)
                                      .where(SportEvent.sport == "tennis",
                                             SportEventStat.stat.in_(["serve_pts", "first_won", "second_won",
                                                                      "return_pts", "return_pts_won"]))).all(),
                      columns=["id", "side", "stat", "v"])
    w = st.pivot_table(index="id", columns=["side", "stat"], values="v", aggfunc="first")
    w.columns = [f"{a}_{b}" for a, b in w.columns]
    ev = ev.merge(w, left_on="id", right_index=True, how="left")
    return ev.sort_values(["date", "id"]).reset_index(drop=True)


def tennis_features(ev: pd.DataFrame, surface_weight: float = 0.5, halflife: float = 20.0) -> pd.DataFrame:
    overall: dict = defaultdict(lambda: 1500.0)
    surf: dict = defaultdict(lambda: 1500.0)
    n: dict = defaultdict(int)
    spw: dict = {}  # EW share of service points won
    rpw: dict = {}
    alpha = 1 - 0.5 ** (1 / halflife)
    rows = []
    for r in ev.itertuples(index=False):
        a, b, s = (r.tour, r.p1), (r.tour, r.p2), r.surface
        e_o = overall[a] - overall[b]
        e_s = surf[(a, s)] - surf[(b, s)]
        sr = np.nan
        if a in spw and b in spw:
            sr = (spw[a] - (1 - rpw[b])) - (spw[b] - (1 - rpw[a]))
        rows.append((e_o, (1 - surface_weight) * e_o + surface_weight * e_s, sr, min(n[a], n[b])))
        y = 1.0 if r.s1 > r.s2 else 0.0
        p = 1 / (1 + 10 ** (-e_o / 400))
        ps = 1 / (1 + 10 ** (-e_s / 400))
        ka, kb = 250 / (n[a] + 5) ** 0.4, 250 / (n[b] + 5) ** 0.4  # FiveThirtyEight tennis K decay
        overall[a] += ka * (y - p)
        overall[b] -= kb * (y - p)
        surf[(a, s)] += ka * (y - ps)
        surf[(b, s)] -= kb * (y - ps)
        n[a] += 1
        n[b] += 1
        for pl, side in ((a, "home"), (b, "away")):
            sp = getattr(r, f"{side}_serve_pts", np.nan)
            if sp and not np.isnan(sp) and sp > 0:
                won = (getattr(r, f"{side}_first_won", 0) or 0) + (getattr(r, f"{side}_second_won", 0) or 0)
                rp = getattr(r, f"{side}_return_pts", np.nan)
                rw = getattr(r, f"{side}_return_pts_won", np.nan)
                spw[pl] = won / sp if pl not in spw else (1 - alpha) * spw[pl] + alpha * won / sp
                if rp and not np.isnan(rp) and rp > 0:
                    rpw[pl] = rw / rp if pl not in rpw else (1 - alpha) * rpw[pl] + alpha * rw / rp
                else:
                    rpw.setdefault(pl, 0.35)
    f = pd.DataFrame(rows, columns=["elo_diff", "surface_elo_diff", "serve_return_diff", "min_prior_matches"])
    return pd.concat([ev.reset_index(drop=True), f], axis=1)


def evaluate_tennis(session: Session, first_test_year: int = 2024, min_prior: int = 5) -> dict:
    ev = tennis_frame(session)
    if ev.empty:
        return {"error": "no completed tennis matches stored"}
    df = tennis_features(ev)
    df["y"] = (df.s1 > df.s2).astype(int)
    df["year"] = pd.to_datetime(df.date).dt.year
    # player order in the charting files is not random (often the winner or the higher seed is listed first);
    # randomise orientation with a fixed seed so the models cannot learn the listing convention.
    rng = np.random.default_rng(7)
    flip = rng.random(len(df)) < 0.5
    for c in ("elo_diff", "surface_elo_diff", "serve_return_diff"):
        df.loc[flip, c] = -df.loc[flip, c]
    df.loc[flip, "y"] = 1 - df.loc[flip, "y"]
    models = {"p_elo": ["elo_diff"], "p_surface_elo": ["surface_elo_diff"],
              "p_surface_elo_serve_return": ["surface_elo_diff", "serve_return_diff"]}
    for c in models:
        df[c] = np.nan
    ok = df.min_prior_matches >= min_prior
    for yr in sorted(x for x in df.year.unique() if x >= first_test_year):
        tr = (df.year < yr) & ok & df.serve_return_diff.notna()
        te = (df.year == yr) & ok & df.serve_return_diff.notna()
        if tr.sum() < 300 or te.sum() == 0:
            continue
        for c, cols in models.items():
            X = df[cols] / pd.Series({"elo_diff": 100, "surface_elo_diff": 100, "serve_return_diff": 0.1})[cols]
            m = LogisticRegression(max_iter=1000, fit_intercept=False).fit(X[tr], df.loc[tr, "y"])
            df.loc[te, c] = m.predict_proba(X[te])[:, 1]
    test = df.dropna(subset=list(models))
    if test.empty:
        return {"error": "not enough matches with prior history"}
    test = test.assign(p_coin=0.5)
    y = test.y.to_numpy()
    out = {"sport": "tennis", "source": "Match Charting Project (charted sample, CC BY-NC-SA)",
           "test_years": f"{test.year.min()}-{test.year.max()}", "n": int(len(test)),
           "benchmark": "no free licensed tennis odds; compared with overall Elo and a 50/50 baseline",
           "caveat": "Charted matches are a non-random sample (big matches, popular players); ratings see only charted matches."}
    out.update(_compare(test, ["p_coin", "p_elo", "p_surface_elo", "p_surface_elo_serve_return"], "p_elo", y))
    return out
