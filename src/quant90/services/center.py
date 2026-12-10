"""Event centre: unified events (club football fixtures + every other sport), form, head-to-head, team profiles,
market history and a plain-language forecast explanation.

Rules baked in:
- Observed facts (scores, prices) are kept apart from model estimates.
- Anything not in the database is returned as an explicit `unavailable` entry with the reason; nothing is invented.
- A forecast for a finished match is a retrospective pre-match view built only from earlier results, labelled as such.
- Every forecast carries the measured gap to the market from our own backtests, including when the market was better.
"""
from __future__ import annotations

import time
from datetime import date, timedelta

import numpy as np
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from quant90.core.odds import devig, overround
from quant90.storage.db import (BacktestRun, Competition, Fixture, PriceObservation, Season, SportEvent, SportEventLine,
                                SportEventStat, Team, TeamMatchStats)

FX = "fx_"
WIN_LOSS_SPORTS = {"american_football", "baseball", "basketball"}
UNAVAILABLE = {
    "injuries": "No licensed injury feed is connected. StatsBomb lineups exist in research data but are research-only and cannot be shown on a paid site.",
    "lineups": "No licensed lineup feed is connected for this event.",
    "players": "No licensed player-level feed is connected for this sport.",
    "live": "Scores are historical or delayed polling, never live.",
}


# ------------------------------------------------------------------ events
def _fx_dict(f: Fixture, comp: str, season: str, home: str, away: str) -> dict:
    return {"id": FX + f.id, "sport": "football", "competition": comp, "season": season, "stage": f.stage,
            "date": f.match_date.isoformat(), "start_local": f.kickoff_local, "start_tz": None, "name": None,
            "home": home, "away": away, "home_score": f.fthg, "away_score": f.ftag, "status": f.status,
            "source": f.result_source_id, "retrieved_at": None,
            "freshness": "historical" if f.status == "completed" else "scheduled_not_live", "result_note": f.result_note}


def _ev_dict(e: SportEvent) -> dict:
    return {"id": e.id, "sport": e.sport, "competition": e.competition, "season": e.season, "stage": e.stage,
            "date": e.event_date.isoformat(), "start_local": e.start_local, "start_tz": e.start_tz, "name": e.name,
            "home": e.home, "away": e.away, "home_score": e.home_score, "away_score": e.away_score, "status": e.status,
            "source": e.source_id, "retrieved_at": e.retrieved_at.isoformat(),
            "freshness": "historical" if e.status == "completed" else "scheduled_not_live", "result_note": None}


def fixture_rows(session: Session, d0: date, d1: date, competition: str | None, demo: bool, team: str | None = None):
    q = (select(Fixture, Competition.name, Season.label, Team.name).join(Competition, Competition.id == Fixture.competition_id)
         .join(Season, Season.id == Fixture.season_id).join(Team, Team.id == Fixture.home_team_id)
         .where(Fixture.match_date.between(d0, d1)))
    if not demo:
        q = q.where(Fixture.is_demo.is_(False))
    if competition:
        q = q.where(Competition.name == competition)
    return q


def list_events(session: Session, d0: date, d1: date, sport: str | None, competition: str | None, status: str | None,
                demo: bool, limit: int = 400) -> list[dict]:
    out: list[dict] = []
    if sport in (None, "", "football"):
        q = fixture_rows(session, d0, d1, competition, demo)
        if status:
            q = q.where(Fixture.status == status)
        away = {t.id: t.name for t in session.execute(select(Team)).scalars()}
        for f, comp, season, home in session.execute(q.limit(limit)).all():
            out.append(_fx_dict(f, comp, season, home, away.get(f.away_team_id, "?")))
    # the same football match can arrive from two sources (Football-Data and openfootball): keep the club-league fixture
    seen: dict[tuple, int] = {}
    for e in out:
        k = (e["competition"], e["date"], e["home_score"], e["away_score"])
        seen[k] = seen.get(k, 0) + 1
    q2 = select(SportEvent).where(SportEvent.event_date.between(d0, d1))
    for col, val in ((SportEvent.sport, sport), (SportEvent.competition, competition), (SportEvent.status, status)):
        if val:
            q2 = q2.where(col == val)
    for e in session.execute(q2.order_by(SportEvent.start_local).limit(limit)).scalars():
        d = _ev_dict(e)
        k = (d["competition"], d["date"], d["home_score"], d["away_score"])
        if d["sport"] == "football" and seen.get(k, 0) > 0:
            seen[k] -= 1  # duplicate of a fixture already listed
            continue
        out.append(d)
    out.sort(key=lambda e: (e["sport"], e["competition"], e["start_local"] or ""))
    return out[:limit]


def get_event(session: Session, ref: str, demo: bool = False) -> dict | None:
    if ref.startswith(FX):
        f = session.get(Fixture, ref[len(FX):])
        if f is None or (f.is_demo and not demo):
            return None
        c, s = session.get(Competition, f.competition_id), session.get(Season, f.season_id)
        return _fx_dict(f, c.name, s.label, session.get(Team, f.home_team_id).name, session.get(Team, f.away_team_id).name)
    e = session.get(SportEvent, ref)
    return _ev_dict(e) if e else None


# ------------------------------------------------------------------ results, form, head-to-head
def _letter(gf, ga) -> str:
    return "W" if gf > ga else ("D" if gf == ga else "L")


def team_results(session: Session, sport: str, team: str, before: date | None = None, limit: int = 20,
                 competition: str | None = None, demo: bool = False) -> list[dict]:
    """Completed results for a team, newest first, as seen from that team."""
    rows: list[dict] = []
    if sport == "football":
        ids = [t for t in session.execute(select(Team.id).where(Team.name == team)).scalars()]
        if ids:
            names = {t.id: t.name for t in session.execute(select(Team)).scalars()}
            comps = {c.id: c.name for c in session.execute(select(Competition)).scalars()}
            q = select(Fixture).where(or_(Fixture.home_team_id.in_(ids), Fixture.away_team_id.in_(ids)),
                                      Fixture.fthg.is_not(None), Fixture.ftag.is_not(None))
            if before:
                q = q.where(Fixture.match_date < before)
            if not demo:
                q = q.where(Fixture.is_demo.is_(False))
            for f in session.execute(q.order_by(Fixture.match_date.desc()).limit(limit * 3)).scalars():
                if competition and comps[f.competition_id] != competition:
                    continue
                home = f.home_team_id in ids
                gf, ga = (f.fthg, f.ftag) if home else (f.ftag, f.fthg)
                rows.append({"id": FX + f.id, "date": f.match_date.isoformat(), "competition": comps[f.competition_id],
                             "venue": "H" if home else "A", "opponent": names[f.away_team_id if home else f.home_team_id],
                             "for": gf, "against": ga, "result": _letter(gf, ga), "source": f.result_source_id})
    q = select(SportEvent).where(SportEvent.sport == sport, or_(SportEvent.home == team, SportEvent.away == team),
                                 SportEvent.status == "completed", SportEvent.home_score.is_not(None), SportEvent.away_score.is_not(None))
    if before:
        q = q.where(SportEvent.event_date < before)
    if competition:
        q = q.where(SportEvent.competition == competition)
    for e in session.execute(q.order_by(SportEvent.event_date.desc()).limit(limit)).scalars():
        home = e.home == team
        gf, ga = (e.home_score, e.away_score) if home else (e.away_score, e.home_score)
        rows.append({"id": e.id, "date": e.event_date.isoformat(), "competition": e.competition, "venue": "H" if home else "A",
                     "opponent": e.away if home else e.home, "for": gf, "against": ga, "result": _letter(gf, ga), "source": e.source_id})
    rows.sort(key=lambda r: r["date"], reverse=True)
    return rows[:limit]


def form_summary(rows: list[dict], n: int = 5) -> dict:
    last = rows[:n]
    return {"n": len(last), "string": "".join(r["result"] for r in last), "matches": last,
            "points_per_game": round(sum({"W": 3, "D": 1, "L": 0}[r["result"]] for r in last) / len(last), 2) if last else None,
            "goals_for_avg": round(float(np.mean([r["for"] for r in last])), 2) if last else None,
            "goals_against_avg": round(float(np.mean([r["against"] for r in last])), 2) if last else None}


def head_to_head(session: Session, sport: str, a: str, b: str, before: date | None, limit: int = 10, demo: bool = False) -> dict:
    rows = [r for r in team_results(session, sport, a, before, 400, demo=demo) if r["opponent"] == b][:limit]
    wa = sum(r["result"] == "W" for r in rows)
    wb = sum(r["result"] == "L" for r in rows)
    return {"n": len(rows), "a": a, "b": b, "a_wins": wa, "b_wins": wb, "draws": len(rows) - wa - wb,
            "matches": rows, "note": "Small samples are noisy; head-to-head rarely adds information beyond team strength." if len(rows) < 8 else None}


# ------------------------------------------------------------------ market
def _fx_market(session: Session, fixture_id: str) -> dict | None:
    rows = session.execute(select(PriceObservation).where(PriceObservation.fixture_id == fixture_id,
                                                          PriceObservation.market_key == "FT:1X2")).scalars().all()
    if not rows:
        return None
    book: dict[tuple[str, str], dict[str, float]] = {}
    src = set()
    for r in rows:
        book.setdefault((r.bookmaker_id, r.phase), {})[r.selection] = r.odds_decimal
        src.add(r.source_id)
    out = []
    for (bm, phase), px in sorted(book.items()):
        if {"H", "D", "A"} <= set(px):
            odds = [px["H"], px["D"], px["A"]]
            p = devig(odds, "power")
            out.append({"bookmaker": bm, "phase": phase, "odds": {"H": px["H"], "D": px["D"], "A": px["A"]},
                        "implied_fair": {"H": round(float(p[0]), 4), "D": round(float(p[1]), 4), "A": round(float(p[2]), 4)},
                        "overround": round(float(overround(odds)), 4)})
    return {"rows": out, "sources": sorted(src), "method": "power de-vig of each bookmaker's own prices",
            "timestamps": "Football-Data publishes no capture time; 'pre_match_snapshot' and 'closing' are the file's own labels."}


def _ev_market(session: Session, event_id: str) -> dict | None:
    rows = session.execute(select(SportEventLine).where(SportEventLine.event_id == event_id)).scalars().all()
    if not rows:
        return None
    ml = {r.selection: r.odds_decimal for r in rows if r.market == "moneyline" and r.phase == "closing" and r.odds_decimal}
    fair = None
    if {"home", "away"} <= set(ml):
        p = devig([ml["home"], ml["away"]], "power")
        fair = {"home": round(float(p[0]), 4), "away": round(float(p[1]), 4)}
    return {"rows": [{"market": r.market, "selection": r.selection, "line": r.line, "odds_decimal": r.odds_decimal,
                      "odds_american": r.odds_american, "phase": r.phase, "source": r.source_id} for r in rows],
            "closing_moneyline_fair": fair, "method": "power de-vig of closing moneyline", "sources": sorted({r.source_id for r in rows})}


# ------------------------------------------------------------------ forecast (research estimate)
_cache: dict[str, tuple[float, object]] = {}


def _cached(key: str, fn, ttl: int = 3600):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (time.time(), val)
    return val


def _backtest_gap(session: Session) -> dict | None:
    run = session.execute(select(BacktestRun).order_by(BacktestRun.created_at.desc()).limit(1)).scalar()
    if run is None:
        return None
    s = run.summary
    g = (s.get("vs_market") or {}).get("holdout", {}).get("elo_logit") or (s.get("vs_market") or {}).get("all", {}).get("elo_logit")
    if not g:
        return None
    return {"run_id": run.id, "created_at": run.created_at.isoformat(), "matches": s.get("n_common"),
            "log_loss_gap_vs_market": round(g["log_loss_diff"], 4), "ci95": [round(g["ci_low"], 4), round(g["ci_high"], 4)],
            "market_better": bool(g["market_beats_model"])}


def _football_frame(session: Session):
    from quant90.models.baselines import elo_history
    from quant90.models.data import load_matches
    def build():
        df = load_matches(session)
        if df.empty:
            return df
        return df.join(elo_history(df))
    return _cached("fb_frame:" + str(session.get_bind().url), build, ttl=6 * 3600)


def forecast_fixture(session: Session, fixture_id: str) -> dict:
    import pandas as pd
    from quant90.models.baselines import EloLogit
    from quant90.models.data import market_probs
    df = _football_frame(session)
    row = df[df.fixture_id == fixture_id] if len(df) else df
    if row.empty:
        return {"available": False, "reason": "This competition is not in the Elo evaluation set (top five leagues only), or the match has no result yet."}
    r = row.iloc[0]
    train = df[df.date < r.date]
    if len(train) < 2000:
        return {"available": False, "reason": "Not enough earlier matches to fit the model without using future data."}
    m = EloLogit().fit(train)
    p = m.predict(row)[0]
    mk = None
    for pref in ("pin_close", "avg_close", "pin_pre", "avg_pre"):
        mp = market_probs(row, pref)[0]
        if np.isfinite(mp).all():
            mk = {"source_set": pref, "H": round(float(mp[0]), 4), "D": round(float(mp[1]), 4), "A": round(float(mp[2]), 4)}
            break
    gap = _backtest_gap(session)
    diff = float(r.elo_home - r.elo_away)
    leader = r.home if diff > 0 else r.away
    est = {"H": round(float(p[0]), 4), "D": round(float(p[1]), 4), "A": round(float(p[2]), 4)}
    return {"available": True, "retrospective": True, "model": "elo_logit",
            "estimate": est, "market_implied": mk,
            "ratings": {"home": round(float(r.elo_home)), "away": round(float(r.elo_away)), "gap": round(diff)},
            "explanation": [
                f"Each team has a rating built only from past results. Before kick-off {r.home} was rated {round(float(r.elo_home))} and {r.away} {round(float(r.elo_away))}, so {leader} was stronger on results by about {abs(round(diff))} points.",
                f"A logistic curve fitted on the {len(train):,} earlier matches turns that gap into chances: home {est['H']:.0%}, draw {est['D']:.0%}, away {est['A']:.0%}.",
                "The model does not see injuries, lineups, rest, motivation or prices.",
                ("The closing market gave " + f"home {mk['H']:.0%}, draw {mk['D']:.0%}, away {mk['A']:.0%}." if mk else "No bookmaker prices are stored for this match, so no market comparison is possible."),
            ],
            "reliability": ({"statement": ("Across %s past matches this model's error was %s the closing market's (log-loss gap %+.3f, 95%% interval %+.3f to %+.3f). A model that is behind the market is not evidence of an edge; treat this as a research estimate, not a recommendation."
                                           % (f"{gap['matches']:,}", "higher than" if gap["market_better"] else "not clearly different from", gap["log_loss_gap_vs_market"], *gap["ci95"])),
                             **gap} if gap else {"statement": "No backtest summary is stored, so its accuracy cannot be stated."}),
            "label": "Retrospective: computed after the fact from results before the match date only. Not a published prediction."}


def _two_way_rating(session: Session, e: dict) -> dict | None:
    sport, comp = e["sport"], e["competition"]
    if sport not in WIN_LOSS_SPORTS or not e["home"] or not e["away"]:
        return None
    d = date.fromisoformat(e["date"])
    rows = session.execute(select(SportEvent.event_date, SportEvent.home, SportEvent.away, SportEvent.home_score, SportEvent.away_score,
                                  SportEvent.neutral).where(SportEvent.sport == sport, SportEvent.competition == comp,
                                  SportEvent.event_date < d, SportEvent.status == "completed",
                                  SportEvent.home_score.is_not(None), SportEvent.away_score.is_not(None))
                           .order_by(SportEvent.event_date)).all()
    if len(rows) < 300:
        return None
    ra: dict[str, float] = {}
    HA, K = 55.0, 20.0
    for _, h, a, hs, as_, neutral in rows:
        rh, rv = ra.get(h, 1500.0), ra.get(a, 1500.0)
        exp = 1 / (1 + 10 ** (-(rh - rv + (0 if neutral else HA)) / 400))
        s = 1.0 if hs > as_ else (0.5 if hs == as_ else 0.0)
        ra[h], ra[a] = rh + K * (s - exp), rv - K * (s - exp)
    rh, rv = ra.get(e["home"]), ra.get(e["away"])
    if rh is None or rv is None:
        return None
    return {"home": rh, "away": rv, "p_home": 1 / (1 + 10 ** (-(rh - rv + HA) / 400)), "n": len(rows)}


def forecast_event(session: Session, e: dict, market: dict | None) -> dict:
    r = _two_way_rating(session, e)
    if r is None:
        return {"available": False, "reason": "No forecast model is evaluated for this sport or there is too little earlier history."}
    mk = market.get("closing_moneyline_fair") if market else None
    return {"available": True, "retrospective": e["status"] == "completed", "model": "two_way_elo",
            "estimate": {"home": round(r["p_home"], 4), "away": round(1 - r["p_home"], 4)},
            "market_implied": mk, "ratings": {"home": round(r["home"]), "away": round(r["away"]), "gap": round(r["home"] - r["away"])},
            "explanation": [f"Ratings come only from the {r['n']:,} earlier results in this competition: {e['home']} {round(r['home'])}, {e['away']} {round(r['away'])}, plus a fixed home-field adjustment.",
                            "The model does not see injuries, starters, weather, rest or prices.",
                            (f"The closing market gave home {mk['home']:.0%}, away {mk['away']:.0%}." if mk else "No closing price is stored for this event, so no market comparison is possible.")],
            "reliability": {"statement": "In our evaluations of NFL and NBA the market or FiveThirtyEight beat this Elo model (docs/07 and docs/10). Parameters are fixed defaults, not tuned. Treat as a research estimate, not a recommendation."},
            "label": "Retrospective research estimate from results before the event date only. Not a published prediction."}


# ------------------------------------------------------------------ stats for an event
def event_stats(session: Session, ref: str) -> list[dict]:
    if ref.startswith(FX):
        out = []
        for s in session.execute(select(TeamMatchStats).where(TeamMatchStats.fixture_id == ref[len(FX):])).scalars():
            for k in ("shots", "shots_on_target", "corners", "fouls", "yellow", "red", "xg"):
                v = getattr(s, k)
                if v is not None:
                    out.append({"side": s.side, "stat": k, "value": v, "source": s.source_id})
        return out
    return [{"side": s.side, "stat": s.stat, "value": s.value, "entity": s.entity, "source": s.source_id}
            for s in session.execute(select(SportEventStat).where(SportEventStat.event_id == ref).limit(120)).scalars()]


def public_context(session: Session, ref: str, demo: bool) -> dict | None:
    """Everything free users may see: facts only."""
    e = get_event(session, ref, demo)
    if e is None:
        return None
    ctx: dict = {"event": e, "stats": event_stats(session, ref), "unavailable": {k: UNAVAILABLE[k] for k in ("injuries", "lineups", "live")},
                 "sources": [e["source"]]}
    if e["home"] and e["away"]:
        d = date.fromisoformat(e["date"])
        ha = team_results(session, e["sport"], e["home"], d, 20, demo=demo)
        aa = team_results(session, e["sport"], e["away"], d, 20, demo=demo)
        ctx["form"] = {"home": form_summary(ha), "away": form_summary(aa)}
        ctx["head_to_head"] = head_to_head(session, e["sport"], e["home"], e["away"], d, demo=demo)
        ctx["as_of"] = "Form and head-to-head use only matches before " + e["date"] + "."
    return ctx


def vip_context(session: Session, ref: str, demo: bool) -> dict | None:
    e = get_event(session, ref, demo)
    if e is None:
        return None
    if ref.startswith(FX):
        market = _fx_market(session, ref[len(FX):])
        fc = forecast_fixture(session, ref[len(FX):])
    else:
        market = _ev_market(session, ref)
        fc = forecast_event(session, e, market)
    return {"market_history": market or {"unavailable": "No stored prices for this event."}, "forecast": fc}


# ------------------------------------------------------------------ teams
def team_profile(session: Session, sport: str, name: str, demo: bool = False) -> dict | None:
    rows = team_results(session, sport, name, None, 400, demo=demo)
    if not rows:
        return None
    last20 = rows[:20]
    def split(v):
        sel = [r for r in rows[:60] if r["venue"] == v]
        return {"n": len(sel), "win_rate": round(sum(r["result"] == "W" for r in sel) / len(sel), 3) if sel else None,
                "goals_for_avg": round(float(np.mean([r["for"] for r in sel])), 2) if sel else None,
                "goals_against_avg": round(float(np.mean([r["against"] for r in sel])), 2) if sel else None}
    up: list[dict] = []
    t0 = date.today()
    for e in session.execute(select(SportEvent).where(SportEvent.sport == sport, or_(SportEvent.home == name, SportEvent.away == name),
                                                      SportEvent.event_date >= t0, SportEvent.status == "scheduled")
                             .order_by(SportEvent.event_date).limit(5)).scalars():
        up.append(_ev_dict(e))
    return {"sport": sport, "name": name, "record_last_20": {k: sum(r["result"] == k for r in last20) for k in "WDL"},
            "form": form_summary(rows, 10), "home": split("H"), "away": split("A"), "recent": rows[:20], "upcoming": up,
            "competitions": sorted({r["competition"] for r in rows[:100]}), "first_result_on_file": rows[-1]["date"], "matches_on_file": len(rows),
            "unavailable": {k: UNAVAILABLE[k] for k in ("players", "injuries")}}


def search_teams(session: Session, q: str, limit: int = 15) -> list[dict]:
    q = q.strip()
    if len(q) < 2:
        return []
    out: list[dict] = []
    for (n,) in session.execute(select(Team.name).where(Team.name.icontains(q)).distinct().limit(limit)).all():
        out.append({"sport": "football", "name": n})
    for sp, n in session.execute(select(SportEvent.sport, SportEvent.home).where(SportEvent.home.icontains(q)).distinct().limit(limit)).all():
        if n and (sp, n) not in {(o["sport"], o["name"]) for o in out}:
            out.append({"sport": sp, "name": n})
    return out[:limit]


def model_record(session: Session) -> dict:
    """Public, unflattering model-versus-market record from the latest stored backtest. Negative results included."""
    run = session.execute(select(BacktestRun).order_by(BacktestRun.created_at.desc()).limit(1)).scalar()
    if run is None:
        return {"available": False, "reason": "No backtest has been stored in this database."}
    s = run.summary
    acc = (s.get("accuracy") or {}).get("all", {})
    vm = (s.get("vs_market") or {}).get("all", {})
    pb = s.get("paper_bets", {})
    rows = []
    exact: dict[str, tuple] = {}
    for m, a in acc.items():
        g = vm.get(m)
        exact[m] = (round(a["log_loss"], 9), round(a["brier"], 9))  # full precision: four-decimal ties are not faults
        rows.append({"model": m, "log_loss": round(a["log_loss"], 4), "brier": round(a["brier"], 4), "n": a["n"],
                     "gap_vs_closing_market": round(g["log_loss_diff"], 4) if g else None,
                     "ci95": [round(g["ci_low"], 4), round(g["ci_high"], 4)] if g else None,
                     "verdict": ("market better" if g and g["market_beats_model"] else "model better" if g and g["model_beats_market"] else "no clear difference") if g else "reference"})
    bets = {m: {"n_bets": v["all"]["n_bets"], "roi": round(v["all"]["roi"], 4), "roi_ci95": [round(x, 4) for x in v["all"]["roi_ci"]]}
            for m, v in pb.items() if isinstance(v, dict) and "all" in v and v["all"].get("roi") is not None}
    warnings = []
    dup: dict[tuple, list[str]] = {}
    for r in rows:
        if r["model"] not in ("market_close", "market_pre"):
            dup.setdefault(exact[r["model"]], []).append(r["model"])
    for names in dup.values():
        if len(names) > 1:
            warnings.append(f"{', '.join(names)} report exactly identical log-loss and Brier scores at full precision, "
                            "which different models should not do, so treat these rows as unverified until the backtest is re-checked.")
    return {"available": True, "warnings": warnings, "run_id": run.id, "created_at": run.created_at.isoformat(), "scope": run.config.get("comps"),
            "test_from": run.config.get("test_from"), "matches": s.get("n_common"), "models": rows, "paper_bets": bets,
            "headline": "Lower log-loss is better. Models are compared with the closing market on the same matches.",
            "paper_note": "Paper bets are hypothetical, at observed prices, with fixed rules decided in advance. No real money."}
