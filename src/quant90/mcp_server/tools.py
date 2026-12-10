"""Tool implementations shared by the MCP server and the dashboard.

Each function takes a SQLAlchemy session and returns an Envelope as a dict: the data, the
sources it came from, validation checks and errors. Functions never invent values: anything the
database does not hold comes back as null or as an explicit 'missing' status.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.orm import Session, aliased

from quant90.core.odds import devig, overround
from quant90.core.provenance import Envelope, SourceRef
from quant90.identity.resolve import load_aliases, normalise
from quant90.storage.db import (Bookmaker, Competition, Fixture, Lineup, Player, Prediction, PriceObservation,
                                Season, Source, SplitsCoverage, Team, TeamMatchStats)

HISTORICAL_NOTE = "Historical record. Not live data."
NOT_COVERED = {
    "NBA (current seasons)": "only ESPN/NBA.com-derived packages found (hoopR, nba_api); upstream terms not cleared",
    "NHL": "only NHL/ESPN-derived packages (fastRhockey); upstream terms not cleared",
    "MLB (current season)": "Retrosheet publishes after the season; MLB Stats API terms not cleared",
    "MMA, boxing, golf, rugby, volleyball, handball, esports": "no licensed free dataset found on GitHub (2026-12-10 search)",
    "live scores": "no licensed free live feed; all scores are delayed or historical",
    "betting splits": "no licensed source configured; never estimated",
}


def _src(session: Session, ids) -> list[SourceRef]:
    out = []
    for sid in sorted(set(i for i in ids if i)):
        s = session.get(Source, sid)
        if s:
            out.append(SourceRef(provider=s.id, url=s.url, licence=s.licence))
    return out


def _env(data, sources=(), errors=(), checks=()) -> dict:
    e = Envelope(data=data, sources=list(sources), errors=list(errors))
    for c in checks:
        e.validation.add(*c)
    return e.model_dump(mode="json")


# ------------------------------------------------------------------ lookups
def find_team(session: Session, name: str) -> list[dict]:
    aliases = load_aliases()
    target = aliases.get(normalise(name), name)
    n = normalise(target)
    teams = session.execute(select(Team)).scalars().all()
    exact = [t for t in teams if normalise(t.name) == n]
    hits = exact or [t for t in teams if n and n in normalise(t.name)]
    return [{"team_id": t.id, "name": t.name, "country": t.country} for t in hits[:10]]


def _one_team(session: Session, name: str):
    hits = find_team(session, name)
    if len(hits) == 1:
        return hits[0], None
    if not hits:
        return None, f"no team matches {name!r}"
    return None, f"{name!r} is ambiguous: {[h['name'] for h in hits]}"


def _fixture_rows(session: Session, cond, limit: int) -> list[dict]:
    H, A = aliased(Team), aliased(Team)
    q = (select(Fixture, H.name, A.name, Season.label)
         .join(H, H.id == Fixture.home_team_id).join(A, A.id == Fixture.away_team_id)
         .join(Season, Season.id == Fixture.season_id).where(cond)
         .order_by(Fixture.match_date.desc()).limit(limit))
    out = []
    for f, hn, an, label in session.execute(q):
        out.append({"fixture_id": f.id, "competition": f.competition_id, "season": label, "date": f.match_date.isoformat(),
                    "kickoff_local": f.kickoff_local, "stage": f.stage, "home": hn, "away": an, "fthg": f.fthg, "ftag": f.ftag,
                    "hthg": f.hthg, "htag": f.htag, "result_note": f.result_note, "neutral": f.neutral,
                    "status": f.status, "source": f.result_source_id, "freshness": "historical", "is_demo": f.is_demo})
    return out


# ------------------------------------------------------------------ tools
def get_fixtures(session: Session, competition: str | None = None, season: str | None = None, team: str | None = None,
                 date_from: str | None = None, date_to: str | None = None, limit: int = 50) -> dict:
    conds, errors = [], []
    if competition:
        conds.append(Fixture.competition_id == competition)
    if season:
        conds.append(Season.label == season)
    if team:
        t, err = _one_team(session, team)
        if err:
            return _env(None, errors=[err])
        conds.append(or_(Fixture.home_team_id == t["team_id"], Fixture.away_team_id == t["team_id"]))
    if date_from:
        conds.append(Fixture.match_date >= date.fromisoformat(date_from))
    if date_to:
        conds.append(Fixture.match_date <= date.fromisoformat(date_to))
    rows = _fixture_rows(session, and_(*conds) if conds else True, min(limit, 500))
    return _env({"fixtures": rows, "count": len(rows), "note": HISTORICAL_NOTE}, _src(session, [r["source"] for r in rows]), errors)


def get_market_observations(session: Session, fixture_id: str, market_key: str | None = None) -> dict:
    q = select(PriceObservation).where(PriceObservation.fixture_id == fixture_id)
    if market_key:
        q = q.where(PriceObservation.market_key == market_key)
    obs = session.execute(q).scalars().all()
    rows = [{"bookmaker": o.bookmaker_id, "market_key": o.market_key, "selection": o.selection, "line": o.line,
             "odds_decimal": o.odds_decimal, "phase": o.phase, "captured_at": o.captured_at.isoformat() if o.captured_at else None,
             "capture_note": o.capture_note, "in_play": o.in_play, "source": o.source_id} for o in obs]
    books = {}
    for r in rows:
        books.setdefault((r["bookmaker"], r["market_key"], r["phase"]), {})[r["selection"]] = r["odds_decimal"]
    derived = []
    order = {"FT:1X2": "HDA"}
    for (bm, mk, ph), sel in books.items():
        keys = list(order.get(mk, sorted(sel)))
        if mk.startswith("FT:TOTAL"):
            keys = ["over", "under"]
        elif mk.startswith("FT:AH"):
            keys = ["home", "away"]
        if not all(k in sel for k in keys):
            continue
        o = [sel[k] for k in keys]
        derived.append({"bookmaker": bm, "market_key": mk, "phase": ph, "overround": overround(o),
                        "fair_probs_power": dict(zip(keys, devig(o, "power").round(4).tolist())),
                        "fair_probs_proportional": dict(zip(keys, devig(o, "proportional").round(4).tolist()))})
    return _env({"observations": rows, "derived": derived, "count": len(rows),
                 "note": "Football-Data.co.uk prices carry no capture time; 'closing' means collected close to kick-off."},
                _src(session, [r["source"] for r in rows]),
                checks=[("prices_present", bool(rows), "no stored prices for this fixture" if not rows else "")])


def get_match(session: Session, fixture_id: str) -> dict:
    rows = _fixture_rows(session, Fixture.id == fixture_id, 1)
    if not rows:
        return _env(None, errors=[f"fixture {fixture_id} not found"])
    m = rows[0]
    stats = [{"side": s.side, "shots": s.shots, "shots_on_target": s.shots_on_target, "corners": s.corners, "fouls": s.fouls,
              "yellow": s.yellow, "red": s.red, "xg": s.xg, "source": s.source_id}
             for s in session.execute(select(TeamMatchStats).where(TeamMatchStats.fixture_id == fixture_id)).scalars()]
    lus = [{"team_id": l.team_id, "player": p.name, "position": l.position, "starter": l.starter, "status": l.lineup_status,
            "source": l.source_id}
           for l, p in session.execute(select(Lineup, Player).join(Player, Player.id == Lineup.player_id)
                                       .where(Lineup.fixture_id == fixture_id))]
    market = get_market_observations(session, fixture_id, "FT:1X2")["data"]["derived"]
    preds = session.execute(select(Prediction.model_id, Prediction.selection, Prediction.probability, Prediction.run_id,
                                   Prediction.as_of, Prediction.mode)
                            .where(Prediction.fixture_id == fixture_id).order_by(Prediction.seq.desc()).limit(60)).all()
    pred = {}
    for mid, sel, p, run, as_of, mode in preds:
        pred.setdefault((mid, run), {"model": mid, "run_id": run, "as_of": as_of.isoformat(), "mode": mode})[sel] = round(p, 4)
    f = session.get(Fixture, fixture_id)
    season = session.get(Season, f.season_id)
    sp = session.execute(select(SplitsCoverage.status, SplitsCoverage.note).where(
        SplitsCoverage.competition_id == f.competition_id, SplitsCoverage.season_label == season.label)).first()
    data = {**m, "team_stats": stats, "lineups": lus, "lineups_available": bool(lus), "market_1x2": market,
            "predictions": list(pred.values()),
            "betting_splits": {"status": sp[0] if sp else "missing", "note": sp[1] if sp else "no licensed splits provider"}}
    return _env(data, _src(session, [m["source"]] + [s["source"] for s in stats] + [l["source"] for l in lus[:1]]))


def get_h2h(session: Session, team_a: str, team_b: str, limit: int = 20) -> dict:
    a, ea = _one_team(session, team_a)
    b, eb = _one_team(session, team_b)
    if ea or eb:
        return _env(None, errors=[e for e in (ea, eb) if e])
    cond = or_(and_(Fixture.home_team_id == a["team_id"], Fixture.away_team_id == b["team_id"]),
               and_(Fixture.home_team_id == b["team_id"], Fixture.away_team_id == a["team_id"]))
    rows = _fixture_rows(session, cond, limit)
    w = {"a_wins": 0, "draws": 0, "b_wins": 0}
    for r in rows:
        if r["fthg"] is None:
            continue
        diff = r["fthg"] - r["ftag"] if r["home"] == a["name"] else r["ftag"] - r["fthg"]
        w["a_wins" if diff > 0 else ("draws" if diff == 0 else "b_wins")] += 1
    return _env({"team_a": a["name"], "team_b": b["name"], "matches": rows, "summary": w,
                 "caveat": "Head-to-head samples are small. The Blacksmith lab found H2H added no predictive value "
                           "beyond the market (hypothesis H4a)."}, _src(session, [r["source"] for r in rows]))


def get_team_stats(session: Session, team: str, competition: str | None = None, season: str | None = None) -> dict:
    t, err = _one_team(session, team)
    if err:
        return _env(None, errors=[err])
    tid = t["team_id"]
    conds = [or_(Fixture.home_team_id == tid, Fixture.away_team_id == tid), Fixture.fthg.is_not(None)]
    if competition:
        conds.append(Fixture.competition_id == competition)
    if season:
        conds.append(Season.label == season)
    q = (select(Fixture.id, Fixture.competition_id, Season.label, Fixture.match_date, Fixture.home_team_id, Fixture.fthg,
                Fixture.ftag, Fixture.result_source_id).join(Season, Season.id == Fixture.season_id).where(and_(*conds)))
    df = pd.DataFrame(session.execute(q).all(), columns=["fid", "comp", "season", "date", "home", "fthg", "ftag", "src"])
    if df.empty:
        return _env({"team": t["name"], "matches": 0}, errors=["no matches for this filter"])
    df["is_home"] = df.home == tid
    df["gf"] = np.where(df.is_home, df.fthg, df.ftag)
    df["ga"] = np.where(df.is_home, df.ftag, df.fthg)
    df["pts"] = np.select([df.gf > df.ga, df.gf == df.ga], [3, 1], 0)
    st = pd.DataFrame(session.execute(select(TeamMatchStats.fixture_id, TeamMatchStats.shots, TeamMatchStats.shots_on_target,
                                             TeamMatchStats.corners).where(TeamMatchStats.team_id == tid,
                                                                           TeamMatchStats.fixture_id.in_(df.fid.tolist()))).all(),
                      columns=["fid", "shots", "sot", "corners"])
    by = []
    for (comp, label), g in df.groupby(["comp", "season"]):
        s = st[st.fid.isin(g.fid)]
        by.append({"competition": comp, "season": label, "played": len(g), "won": int((g.gf > g.ga).sum()),
                   "drawn": int((g.gf == g.ga).sum()), "lost": int((g.gf < g.ga).sum()), "gf": int(g.gf.sum()),
                   "ga": int(g.ga.sum()), "points": int(g.pts.sum()), "ppg": round(g.pts.mean(), 3),
                   "home_ppg": round(g[g.is_home].pts.mean(), 3) if g.is_home.any() else None,
                   "away_ppg": round(g[~g.is_home].pts.mean(), 3) if (~g.is_home).any() else None,
                   "shots_per_match": round(s.shots.mean(), 2) if len(s) and s.shots.notna().any() else None,
                   "sot_per_match": round(s.sot.mean(), 2) if len(s) and s.sot.notna().any() else None,
                   "stats_matches": int(len(s))})
    last = df.sort_values("date").tail(10)
    return _env({"team": t["name"], "by_season": by, "last_10_form": "".join(np.where(last.gf > last.ga, "W",
                                                                                     np.where(last.gf == last.ga, "D", "L"))),
                 "last_match_date": str(df.date.max()), "note": HISTORICAL_NOTE}, _src(session, df.src.unique()))


def get_player_lineups(session: Session, fixture_id: str) -> dict:
    d = get_match(session, fixture_id)
    if d["data"] is None:
        return d
    lus = d["data"]["lineups"]
    return _env({"fixture_id": fixture_id, "lineups": lus, "available": bool(lus),
                 "note": "Line-ups exist only where StatsBomb published open data." if not lus else "Confirmed line-ups (historical)."},
                d["sources"] and [SourceRef(**s) for s in d["sources"]])


def run_model(session: Session, home: str, away: str, competition: str, as_of: str | None = None,
              model: str = "dixon_coles") -> dict:
    """Fit Dixon-Coles (or Poisson) on matches strictly before `as_of` and price the fixture."""
    from quant90.models.data import load_matches
    from quant90.models.dixon_coles import DixonColes, matrix_markets
    h, eh = _one_team(session, home)
    a, ea = _one_team(session, away)
    if eh or ea:
        return _env(None, errors=[e for e in (eh, ea) if e])
    df = load_matches(session, (competition,))
    if df.empty:
        return _env(None, errors=[f"no matches stored for competition {competition}"])
    cutoff = pd.Timestamp(as_of) if as_of else df.date.max() + pd.Timedelta(days=1)
    train = df[df.date < cutoff]
    m = DixonColes(fit_rho=(model == "dixon_coles")).fit(train)
    M = m.predict_matrix(competition, h["team_id"], a["team_id"])
    if M is None:
        return _env(None, errors=["model abstains: a team has fewer than 5 matches in this competition in the 3-year "
                                  "window before the cutoff"])
    p = m.params[competition]
    out = {"model": m.name, "model_version": m.version, "family": "independent (no bookmaker input)",
           "home": h["name"], "away": a["name"], "competition": competition, "trained_through": str(train.date.max().date()),
           "training_matches": p["n_matches"], "converged": p["converged"], "probabilities": matrix_markets(M),
           "caveat": "Model estimate, not a fact. In the stored backtest this model was less accurate than the "
                     "de-vigged Pinnacle closing line."}
    later = df[(df.date >= cutoff) & (df.home_id == h["team_id"]) & (df.away_id == a["team_id"])]
    if len(later):
        r = later.iloc[0]
        out["next_stored_fixture"] = {"fixture_id": r.fixture_id, "date": str(r.date.date()),
                                      "result": f"{r.fthg}-{r.ftag}"}
    return _env(out, _src(session, ["football_data_uk"]),
                checks=[("trained_before_cutoff", bool(train.date.max() < cutoff), str(cutoff.date()), True),
                        ("optimizer_converged", p["converged"], "")])


def evaluate_hypothesis(session: Session, name: str) -> dict:
    """Pre-defined, reproducible tests computed from the database."""
    from quant90.core.metrics import cluster_bootstrap
    from quant90.models.data import load_matches, market_probs
    if name == "market_vs_models":
        from quant90.reporting.report import latest_run
        run = latest_run(session)
        if run is None:
            return _env(None, errors=["no backtest stored; run `quant90 backtest`"])
        return _env({"run_id": run.id, "vs_market": run.summary["vs_market"], "paper_bets": run.summary["paper_bets"]},
                    _src(session, ["football_data_uk"]))
    multi = {"nfl_elo_vs_closing_line": ("american_football", "NFL", "2006"),
             "nba_elo_vs_538": ("basketball", "NBA", "1990"), "mlb_elo_calibration": ("baseball", "MLB", "2005")}
    if name in multi:
        from quant90.backtest.multisport_eval import evaluate_sport
        r = evaluate_sport(session, *multi[name])
        src = {"american_football": "nflverse", "basketball": "fivethirtyeight_nba", "baseball": "retrosheet"}[multi[name][0]]
        return _env(r, _src(session, [src]), errors=[r["error"]] if "error" in r else [])
    df = load_matches(session)
    if name == "favourite_longshot":
        P = market_probs(df, "pin_close", "proportional")
        O = df[["pin_close_H", "pin_close_D", "pin_close_A"]].to_numpy(float)
        rows = []
        y = df.y.to_numpy()
        dates = df.date.dt.date.astype(str).to_numpy()
        bands = [(1.0, 1.5), (1.5, 2.0), (2.0, 3.0), (3.0, 5.0), (5.0, 10.0), (10.0, 1000.0)]
        for lo, hi in bands:
            r, c = np.nonzero((O >= lo) & (O < hi) & np.isfinite(P))
            if not len(r):
                continue
            pnl = np.where(y[r] == c, O[r, c] - 1, -1.0)
            b = cluster_bootstrap(pnl, dates[r], n=1000)
            rows.append({"odds_band": f"{lo}-{hi}", "n": int(len(r)), "roi_at_pinnacle_close": round(b["mean"], 4),
                         "ci": [round(b["ci_low"], 4), round(b["ci_high"], 4)]})
        return _env({"hypothesis": "Returns at the Pinnacle close fall as odds lengthen (favourite-longshot bias)",
                     "bands": rows, "note": "Flat 1-unit stakes on every selection in the band; research only."},
                    _src(session, ["football_data_uk"]))
    if name == "home_advantage_by_season":
        g = df.groupby(["comp", "season"]).agg(n=("y", "size"), home_win=("y", lambda s: (s == 0).mean()),
                                               draw=("y", lambda s: (s == 1).mean()),
                                               goal_diff=("fthg", "mean")).reset_index()
        g["goal_diff"] = g["goal_diff"] - df.groupby(["comp", "season"]).ftag.mean().to_numpy()
        return _env({"hypothesis": "Home advantage by competition and season (2020/21 played largely without crowds)",
                     "rows": g.round(4).to_dict("records")}, _src(session, ["football_data_uk"]))
    return _env(None, errors=[f"unknown hypothesis {name!r}; choose market_vs_models, favourite_longshot, "
                              "home_advantage_by_season, nfl_elo_vs_closing_line, nba_elo_vs_538, mlb_elo_calibration"])


def get_coverage(session: Session, competition: str | None = None, detail: bool = False) -> dict:
    from quant90.reporting.coverage import coverage_matrix, coverage_summary
    df = coverage_matrix(session) if detail else coverage_summary(session)
    if competition is not None and not df.empty:
        df = df[df.comp == competition]
    return _env({"rows": df.astype(str).to_dict("records"),
                 "live_data": "No live source is active. All data is historical.",
                 "splits": "No licensed betting-splits provider is configured; every competition-season is 'missing'."},
                _src(session, ["football_data_uk", "openfootball_ucl", "statsbomb_open"]))


def check_source_health(session: Session, check_network: bool = False) -> dict:
    from quant90.ingest.pipeline import data_dir
    from quant90.reporting.health import source_health
    return _env({"sources": source_health(session, data_dir(), check_network=check_network)})


def get_prediction_history(session: Session, fixture_id: str | None = None, model_id: str | None = None,
                           limit: int = 100) -> dict:
    q = select(Prediction).order_by(Prediction.seq.desc()).limit(min(limit, 1000))
    if fixture_id:
        q = q.where(Prediction.fixture_id == fixture_id)
    if model_id:
        q = q.where(Prediction.model_id == model_id)
    rows = [{"seq": p.seq, "fixture_id": p.fixture_id, "run_id": p.run_id, "model": p.model_id, "version": p.model_version,
             "family": p.family, "market": p.market_key, "selection": p.selection, "probability": p.probability,
             "as_of": p.as_of.isoformat(), "mode": p.mode, "record_hash": p.record_hash}
            for p in session.execute(q).scalars()]
    return _env({"predictions": rows, "count": len(rows)})


def generate_report(session: Session, run_id: str | None = None) -> dict:
    from quant90.reporting.report import backtest_markdown, latest_run
    run = latest_run(session, run_id)
    if run is None:
        return _env(None, errors=["no backtest run stored"])
    return _env({"run_id": run.id, "markdown": backtest_markdown(run)}, _src(session, ["football_data_uk"]))


def search_teams(session: Session, query: str) -> dict:
    return _env({"teams": find_team(session, query)})


# ------------------------------------------------------------------ multi-sport
def _freshness(ev_status: str) -> str:
    return "historical" if ev_status == "completed" else "scheduled_not_live"


def sports_overview(session: Session) -> dict:
    from quant90.storage.db import SportEvent
    q = (select(SportEvent.sport, SportEvent.competition, SportEvent.source_id, SportEvent.status, func.count(),
                func.min(SportEvent.event_date), func.max(SportEvent.event_date), func.max(SportEvent.retrieved_at))
         .group_by(SportEvent.sport, SportEvent.competition, SportEvent.source_id, SportEvent.status))
    rows = [{"sport": a, "competition": b, "source": c, "status": d, "events": n, "first": str(f), "last": str(l),
             "retrieved_at": r.isoformat() if r else None} for a, b, c, d, n, f, l, r in session.execute(q)]
    football = session.execute(select(func.count(Fixture.id), func.min(Fixture.match_date), func.max(Fixture.match_date))).one()
    return _env({"rows": rows, "club_football_fixtures": {"count": football[0], "first": str(football[1]), "last": str(football[2])},
                 "live_data": "No live feed is connected. 'scheduled' events come from periodically refreshed files.",
                 "not_covered": NOT_COVERED},
                _src(session, {r["source"] for r in rows}))


def get_sport_events(session: Session, sport: str | None = None, competition: str | None = None, season: str | None = None,
                     team: str | None = None, status: str | None = None, date_from: str | None = None,
                     date_to: str | None = None, limit: int = 100) -> dict:
    from quant90.storage.db import SportEvent
    q = select(SportEvent)
    for col, val in ((SportEvent.sport, sport), (SportEvent.competition, competition), (SportEvent.season, season),
                     (SportEvent.status, status)):
        if val:
            q = q.where(col == val)
    if team:
        q = q.where(or_(SportEvent.home == team, SportEvent.away == team))
    if date_from:
        q = q.where(SportEvent.event_date >= date.fromisoformat(date_from))
    if date_to:
        q = q.where(SportEvent.event_date <= date.fromisoformat(date_to))
    order = SportEvent.event_date.asc() if status == "scheduled" else SportEvent.event_date.desc()
    rows = [{"event_id": e.id, "sport": e.sport, "competition": e.competition, "season": e.season, "stage": e.stage,
             "date": e.event_date.isoformat(), "start_local": e.start_local, "start_tz": e.start_tz, "name": e.name,
             "home": e.home, "away": e.away, "home_score": e.home_score, "away_score": e.away_score, "status": e.status,
             "neutral": e.neutral, "source": e.source_id, "retrieved_at": e.retrieved_at.isoformat(),
             "freshness": _freshness(e.status)} for e in session.execute(q.order_by(order).limit(min(limit, 1000))).scalars()]
    return _env({"events": rows, "count": len(rows)}, _src(session, {r["source"] for r in rows}))


def get_sport_event(session: Session, event_id: str) -> dict:
    from quant90.core.odds import devig
    from quant90.storage.db import SportEvent, SportEventForecast, SportEventLine, SportEventResult
    e = session.get(SportEvent, event_id)
    if e is None:
        return _env(None, errors=[f"event {event_id} not found"])
    lines = [{"market": l.market, "selection": l.selection, "line": l.line, "odds_american": l.odds_american,
              "odds_decimal": l.odds_decimal, "phase": l.phase, "note": l.capture_note, "source": l.source_id}
             for l in session.execute(select(SportEventLine).where(SportEventLine.event_id == event_id)).scalars()]
    ml = {l["selection"]: l["odds_decimal"] for l in lines if l["market"] == "moneyline" and l["odds_decimal"]}
    fair = None
    if {"home", "away"} <= set(ml):
        p = devig([ml["home"], ml["away"]], "power")
        fair = {"home": round(float(p[0]), 4), "away": round(float(p[1]), 4), "method": "power de-vig of closing moneyline"}
    res = [{"competitor": r.competitor, "team": r.team, "position": r.position, "position_text": r.position_text,
            "grid": r.grid, "points": r.points, "status": r.status_text}
           for r in session.execute(select(SportEventResult).where(SportEventResult.event_id == event_id)
                                    .order_by(SportEventResult.position.is_(None), SportEventResult.position)).scalars()]
    fc = [{"model": f.model, "prob_home": f.prob_home, "detail": f.detail, "source": f.source_id}
          for f in session.execute(select(SportEventForecast).where(SportEventForecast.event_id == event_id)).scalars()]
    data = {"event_id": e.id, "sport": e.sport, "competition": e.competition, "season": e.season, "stage": e.stage,
            "date": e.event_date.isoformat(), "start_local": e.start_local, "start_tz": e.start_tz, "name": e.name,
            "home": e.home, "away": e.away, "home_score": e.home_score, "away_score": e.away_score, "status": e.status,
            "freshness": _freshness(e.status), "detail": e.detail, "lines": lines, "market_fair_probs": fair,
            "results": res, "third_party_forecasts": fc, "retrieved_at": e.retrieved_at.isoformat()}
    return _env(data, _src(session, [e.source_id]))


def get_provider_status(session: Session) -> dict:
    from quant90.reporting.monitor import issue_counts, open_issues, provider_status
    return _env({"providers": provider_status(session), "issue_counts": issue_counts(session),
                 "open_issues": open_issues(session, 50)})


# ------------------------------------------------------------------ QUANT90 GLOBAL tools
def _event_row(e) -> dict:
    return {"event_id": e.id, "sport": e.sport, "competition": e.competition, "season": e.season, "stage": e.stage,
            "date": e.event_date.isoformat(), "start_local": e.start_local, "start_tz": e.start_tz, "name": e.name,
            "home": e.home, "away": e.away, "home_score": e.home_score, "away_score": e.away_score, "status": e.status,
            "source": e.source_id, "retrieved_at": e.retrieved_at.isoformat(), "freshness": _freshness(e.status),
            "other_source_result": ({"football_data_uk": (e.detail or {}).get("football_data_uk_result")}
                                    if (e.detail or {}).get("football_data_uk_result") else None)}


def events_on_date(session: Session, day: str | None = None, sport: str | None = None) -> dict:
    """Every stored event on one date (default: today, UTC), all sports."""
    from quant90.storage.db import SportEvent
    d = date.fromisoformat(day) if day else date.today()
    q = select(SportEvent).where(SportEvent.event_date == d)
    if sport:
        q = q.where(SportEvent.sport == sport)
    rows = [_event_row(e) for e in session.execute(q.order_by(SportEvent.sport, SportEvent.start_local)).scalars()]
    fx = session.execute(select(func.count(Fixture.id)).where(Fixture.match_date == d)).scalar()
    return _env({"date": d.isoformat(), "events": rows, "count": len(rows), "club_football_fixture_rows": fx,
                 "note": "Scheduled polling only. A 'scheduled' event may already have started; scores are not live."},
                _src(session, {r["source"] for r in rows}))


def upcoming_fixtures(session: Session, competition: str | None = None, sport: str | None = None, days: int = 14) -> dict:
    from quant90.storage.db import SportEvent
    today = date.today()
    q = select(SportEvent).where(SportEvent.status.in_(["scheduled", "postponed"]),
                                 SportEvent.event_date.between(today, today + timedelta(days=min(days, 120))))
    if competition:
        q = q.where(SportEvent.competition == competition)
    if sport:
        q = q.where(SportEvent.sport == sport)
    rows = [_event_row(e) for e in session.execute(q.order_by(SportEvent.event_date, SportEvent.start_local).limit(500)).scalars()]
    return _env({"from": today.isoformat(), "days": days, "events": rows, "count": len(rows)},
                _src(session, {r["source"] for r in rows}))


def compare_competitors(session: Session, a: str, b: str, sport: str | None = None, last_n: int = 10) -> dict:
    """Head-to-head and recent form for two teams or athletes from the multi-sport event table."""
    from quant90.storage.db import SportEvent
    base = [SportEvent.status == "completed"] + ([SportEvent.sport == sport] if sport else [])
    h2h = session.execute(select(SportEvent).where(*base, or_(and_(SportEvent.home == a, SportEvent.away == b),
                                                              and_(SportEvent.home == b, SportEvent.away == a)))
                          .order_by(SportEvent.event_date.desc()).limit(50)).scalars().all()

    def form(name):
        evs = session.execute(select(SportEvent).where(*base, or_(SportEvent.home == name, SportEvent.away == name))
                              .order_by(SportEvent.event_date.desc()).limit(last_n)).scalars().all()
        w = d = l = 0
        for e in evs:
            mine, theirs = (e.home_score, e.away_score) if e.home == name else (e.away_score, e.home_score)
            if mine is None or theirs is None:
                continue
            w, d, l = w + (mine > theirs), d + (mine == theirs), l + (mine < theirs)
        return {"name": name, "matches": len(evs), "won": w, "drawn": d, "lost": l, "events": [_event_row(e) for e in evs]}

    fa, fb = form(a), form(b)
    errors = [f"no completed events found for {n!r} (names must match the source spelling)" for n, f in ((a, fa), (b, fb))
              if f["matches"] == 0]
    tally = {a: 0, b: 0, "draw": 0}
    for e in h2h:
        if e.home_score is None:
            continue
        win = e.home if e.home_score > e.away_score else (e.away if e.away_score > e.home_score else "draw")
        tally[win if win in tally else "draw"] += 1
    srcs = {e.source_id for e in h2h} | {r["source"] for r in fa["events"] + fb["events"]}
    return _env({"head_to_head": {"count": len(h2h), "tally": tally, "events": [_event_row(e) for e in h2h[:20]]},
                 "form": [fa, fb], "note": "Form counts results only; it is not a rating and has no confidence score."},
                _src(session, srcs), errors)


def sport_event_detail(session: Session, event_id: str) -> dict:
    """get_sport_event plus period scores, team/athlete stats and the latest odds snapshot per bookmaker."""
    from quant90.storage.db import SportEventPeriod, SportEventPrice, SportEventStat
    env = get_sport_event(session, event_id)
    if env.get("data") is None:
        return env
    periods = [{"period": p.period, "home": p.home, "away": p.away, "source": p.source_id} for p in session.execute(
        select(SportEventPeriod).where(SportEventPeriod.event_id == event_id).order_by(SportEventPeriod.seq)).scalars()]
    stats = [{"entity": x.entity, "side": x.side, "stat": x.stat, "value": x.value, "source": x.source_id}
             for x in session.execute(select(SportEventStat).where(SportEventStat.event_id == event_id)).scalars()]
    px = pd.DataFrame([{"bookmaker": p.bookmaker, "market": p.market, "selection": p.selection, "line": p.line,
                        "odds": p.odds_decimal, "captured_at": p.captured_at} for p in session.execute(
        select(SportEventPrice).where(SportEventPrice.event_id == event_id)).scalars()])
    odds = None
    if not px.empty:
        latest = px.sort_values("captured_at").groupby(["bookmaker", "market", "selection"], dropna=False).tail(1)
        h2h = latest[latest.market == "h2h"].pivot_table(index="bookmaker", columns="selection", values="odds")
        best = h2h.max().to_dict() if not h2h.empty else {}
        fair = None
        if not h2h.empty and h2h.dropna().shape[0]:
            med = h2h.dropna().median()
            p = devig(med.to_list(), "power")
            fair = {k: round(float(v), 4) for k, v in zip(med.index, p)} | {"method": "power de-vig of median bookmaker price"}
        odds = {"snapshots": int(px.captured_at.nunique()), "bookmakers": int(px.bookmaker.nunique()),
                "first_capture": px.captured_at.min().isoformat(), "last_capture": px.captured_at.max().isoformat(),
                "best_price": best, "overround_median": float(overround(h2h.dropna().median().to_list())) if fair else None,
                "fair_probs": fair, "latest": latest.astype({"captured_at": str}).to_dict("records")[:200]}
    env["data"].update({"periods": periods, "stats": stats, "odds_snapshots": odds})
    return env


SPORT_MODELS = {"nfl_epa": "NFL: Elo + rolling EPA/play vs closing moneyline",
                "tennis_surface": "Tennis: surface Elo + serve/return vs overall Elo (charted matches)",
                "nfl_elo": "NFL: Elo vs closing moneyline", "nba_elo": "NBA: Elo vs FiveThirtyEight (1946-2015)",
                "mlb_elo": "MLB: Elo calibration (2000-2025)"}


def run_sport_model(session: Session, name: str) -> dict:
    """Walk-forward evaluation of a sport-specific model with log loss, Brier, ECE and bootstrap CIs."""
    from quant90.backtest.multisport_eval import evaluate_sport
    from quant90.models.sport_models import evaluate_nfl_epa, evaluate_tennis
    fns = {"nfl_epa": lambda: evaluate_nfl_epa(session), "tennis_surface": lambda: evaluate_tennis(session),
           "nfl_elo": lambda: evaluate_sport(session, "american_football", "NFL", "2015"),
           "nba_elo": lambda: evaluate_sport(session, "basketball", "NBA", "1990"),
           "mlb_elo": lambda: evaluate_sport(session, "baseball", "MLB", "2010")}
    if name not in fns:
        return _env(None, errors=[f"unknown model {name!r}; choose from {sorted(fns)}"])
    res = fns[name]()
    if "calibration" in str(res):
        for m in res.get("models", {}).values():
            m.pop("calibration", None)
    return _env(res | {"uncertainty": "Differences are mean per-event log-loss gaps with 95% bootstrap intervals "
                                      "clustered by date. An interval that includes 0 means no demonstrated difference."},
                errors=[res["error"]] if "error" in res else [])


def daily_report(session: Session, day: str | None = None) -> dict:
    """Multi-sport daily briefing built only from stored data: today's events, upcoming week, recent results,
    provider freshness, open data issues and what is not covered."""
    from quant90.reporting.monitor import issue_counts, provider_status
    from quant90.storage.db import SportEvent
    d = date.fromisoformat(day) if day else date.today()
    today = session.execute(select(SportEvent.sport, SportEvent.status, func.count()).where(SportEvent.event_date == d)
                            .group_by(SportEvent.sport, SportEvent.status)).all()
    week = session.execute(select(SportEvent.sport, SportEvent.competition, func.count())
                           .where(SportEvent.status == "scheduled", SportEvent.event_date.between(d, d + timedelta(days=7)))
                           .group_by(SportEvent.sport, SportEvent.competition)).all()
    recent = [_event_row(e) for e in session.execute(
        select(SportEvent).where(SportEvent.status == "completed",
                                 SportEvent.event_date.between(d - timedelta(days=2), d))
        .order_by(SportEvent.event_date.desc()).limit(60)).scalars()]
    prov = provider_status(session)
    stale = [p for p in prov if p["state"].startswith(("stale", "failing")) or "failures" in p["state"]]
    return _env({"date": d.isoformat(),
                 "today": [{"sport": a, "status": b, "events": n} for a, b, n in today],
                 "next_7_days": [{"sport": a, "competition": b, "scheduled": n} for a, b, n in week],
                 "results_last_48h": recent,
                 "providers_needing_attention": stale, "issue_counts": issue_counts(session),
                 "not_covered": NOT_COVERED,
                 "standing_findings": "In every backtest so far the closing market beat our models (football, NFL); "
                                      "538 beat our NBA Elo. No model output here is a betting recommendation.",
                 "data_mode": "scheduled polling; no live data"},
                _src(session, {r["source"] for r in recent}))
