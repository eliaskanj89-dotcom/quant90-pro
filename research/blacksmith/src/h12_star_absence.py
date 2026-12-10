"""H12 / claim C15: do markets overreact to a star player's absence? Reads the QUANT90 database.

Run: QUANT90_DB_URL=sqlite:///data/quant90.sqlite python research/blacksmith/src/h12_star_absence.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from quant90.core.metrics import cluster_bootstrap  # noqa: E402
from quant90.core.odds import devig  # noqa: E402
from quant90.storage.db import get_engine, session_factory  # noqa: E402

MIN_PRIOR = 8


def run(session) -> dict:
    fx = pd.DataFrame(session.execute(text("""
        SELECT f.id, f.competition_id comp, f.match_date d, f.home_team_id h, f.away_team_id a, f.fthg, f.ftag
        FROM fixture f JOIN season s ON s.id=f.season_id
        WHERE s.label='2015/16' AND f.competition_id IN ('E0','SP1','D1','I1','F1')
          AND f.id IN (SELECT fixture_id FROM player_match_stats WHERE source_id='statsbomb_open')""")).mappings().all())
    px = pd.DataFrame(session.execute(text("""
        SELECT fixture_id id, selection, odds_decimal o FROM price_observation
        WHERE bookmaker_id='pinnacle' AND phase='closing' AND market_key='FT:1X2'""")).mappings().all())
    px = px[px.id.isin(fx.id)].pivot_table(index="id", columns="selection", values="o")
    pxg = pd.DataFrame(session.execute(text("""
        SELECT fixture_id id, team_id t, player_id p, xg FROM player_match_stats WHERE source_id='statsbomb_open'""")).mappings().all())
    xi = pd.DataFrame(session.execute(text("""
        SELECT fixture_id id, team_id t, player_id p FROM lineup WHERE source_id='statsbomb_open' AND starter=1""")).mappings().all())
    fx = fx.merge(px, left_on="id", right_index=True).sort_values(["d", "id"])
    starters = xi.groupby(["id", "t"]).p.apply(set).to_dict()
    rows = []
    team_matches = pd.concat([fx.assign(team=fx.h, side="H"), fx.assign(team=fx.a, side="A")]).sort_values(["d", "id"])
    for team, g in team_matches.groupby("team"):
        cum: dict[str, float] = {}
        n_prior = 0
        for r in g.itertuples(index=False):
            if n_prior >= MIN_PRIOR and cum:
                star = max(cum, key=cum.get)
                absent = star not in starters.get((r.id, team), {star})
                p = devig([r.H, r.D, r.A], "power")
                j = 0 if r.side == "H" else 2
                gf, ga = (r.fthg, r.ftag) if r.side == "H" else (r.ftag, r.fthg)
                pts = 3 if gf > ga else (1 if gf == ga else 0)
                exp_pts = 3 * p[j] + p[1]
                odds = r.H if r.side == "H" else r.A
                rows.append({"id": r.id, "date": str(r.d), "comp": r.comp, "absent": absent, "pts_minus_exp": pts - exp_pts,
                             "pnl": (odds - 1) if gf > ga else -1.0})
            mx = pxg[(pxg.id == r.id) & (pxg.t == team)]
            for p_, x in zip(mx.p, mx.xg):
                cum[p_] = cum.get(p_, 0.0) + (x or 0.0)
            n_prior += 1
    df = pd.DataFrame(rows)
    out = {"matches_scored": int(len(df)), "star_absent": int(df.absent.sum())}
    for flag, g in df.groupby("absent"):
        b = cluster_bootstrap(g.pnl.to_numpy(), g.date.to_numpy(), n=2000)
        e = cluster_bootstrap(g.pts_minus_exp.to_numpy(), g.date.to_numpy(), n=2000)
        out["absent" if flag else "present"] = {"n": int(len(g)), "roi": b["mean"], "roi_ci": [b["ci_low"], b["ci_high"]],
                                                "points_minus_expected": e["mean"], "pme_ci": [e["ci_low"], e["ci_high"]]}
    a = out.get("absent", {})
    out["verdict"] = ("supported" if a and a["roi_ci"][0] > 0 else
                      "contradicted" if a and a["roi_ci"][1] < 0 else "not supported (CI includes zero)")
    return out


if __name__ == "__main__":
    S = session_factory(get_engine())
    with S() as s:
        res = run(s)
    print(json.dumps(res, indent=2))
