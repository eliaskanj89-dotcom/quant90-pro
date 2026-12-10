"""Prospective paper-testing: forecasts are recorded BEFORE events, locked, and scored after settlement.

Rules (all enforced in code and tests):
- A forecast can only be issued while the event is scheduled, has no result, and has not started.
- One record per (event, model). Records are append-only (database triggers) and hash-chained.
- An abstention is a record too. Nothing is skipped silently, nothing is forced: there is no daily quota.
- Scoring uses only forecasts issued before the event, against the official result, for ALL of them, good or bad.
- Every model is compared with a naive base-rate model, and with the market when a price existed at issue time.
- No claim of an edge: the evaluation reports intervals and a plain verdict, and says "insufficient" under 30 scored events.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from quant90.core.odds import devig
from quant90.storage.commercial import ProspectiveForecast
from quant90.storage.db import Competition, SportEvent, SportEventLine, Team

MIN_SCORED = 30
WIN_LOSS = {"american_football", "baseball", "basketball"}
VERSIONS = {"elo_two_way": "1 (K=20, home=55, start=1500, fixed in advance)", "elo_logit": "1 (baselines.EloLogit, fit on completed matches)",
            "base_rate": "1 (competition home/draw/away frequencies)"}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def start_utc(e: SportEvent) -> datetime | None:
    """Kick-off in UTC when the source gives a local time and a time zone; otherwise None."""
    if not e.start_local or not e.start_tz:
        return None
    try:
        h, m = (int(x) for x in e.start_local.split(":")[:2])
        return datetime(e.event_date.year, e.event_date.month, e.event_date.day, h, m, tzinfo=ZoneInfo(e.start_tz)).astimezone(timezone.utc)
    except Exception:  # noqa: BLE001
        return None


def can_issue(e: SportEvent, now: datetime) -> str | None:
    """None if a forecast may be recorded, otherwise the reason it may not."""
    if e.status != "scheduled" or e.home_score is not None or e.away_score is not None:
        return "event is not scheduled or already has a result"
    st = start_utc(e)
    if st is not None:
        return None if now < st else "event has started"
    return None if e.event_date > now.date() else "start time unknown and the event date is not in the future"


def _hash(prev: str, seq: int, ref: str, model: str, issued: datetime, probs, abstain) -> str:
    body = json.dumps({"p": prev, "s": seq, "e": ref, "m": model, "t": issued.astimezone(timezone.utc).isoformat(),
                       "pr": probs, "ab": abstain}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


def _append(session: Session, e: SportEvent, model: str, probs, abstain, market, features, now: datetime) -> ProspectiveForecast | None:
    reason = can_issue(e, now)
    if reason:
        raise ValueError(reason)
    if session.execute(select(ProspectiveForecast.id).where(ProspectiveForecast.event_ref == e.id, ProspectiveForecast.model == model)).first():
        return None  # already locked: never overwritten
    last = session.execute(select(ProspectiveForecast).order_by(ProspectiveForecast.seq.desc()).limit(1)).scalar()
    seq, prev = (last.seq + 1, last.hash) if last else (1, "0" * 64)
    st = start_utc(e)
    row = ProspectiveForecast(seq=seq, event_ref=e.id, sport=e.sport, competition=e.competition, home=e.home, away=e.away,
                              event_date=e.event_date, start_utc=st.isoformat() if st else None, model=model,
                              model_version=VERSIONS[model], issued_at=now, probs=probs, abstain_reason=abstain, market=market,
                              features=features, prev_hash=prev, hash=_hash(prev, seq, e.id, model, now, probs, abstain))
    session.add(row)
    session.flush()
    return row


def verify_chain(session: Session) -> tuple[bool, int, int | None]:
    prev, n = "0" * 64, 0
    for r in session.execute(select(ProspectiveForecast).order_by(ProspectiveForecast.seq)).scalars():
        n += 1
        if r.prev_hash != prev or r.hash != _hash(prev, r.seq, r.event_ref, r.model, r.issued_at, r.probs, r.abstain_reason):
            return False, n, r.seq
        prev = r.hash
    return True, n, None


# ------------------------------------------------------------------ market view available at issue time
def _market_for(session: Session, e: SportEvent) -> dict | None:
    rows = session.execute(select(SportEventLine).where(SportEventLine.event_id == e.id, SportEventLine.market == "moneyline")).scalars().all()
    ml = {r.selection: r for r in rows if r.odds_decimal}
    if {"home", "away"} <= set(ml):
        p = devig([ml["home"].odds_decimal, ml["away"].odds_decimal], "power")
        return {"home": round(float(p[0]), 4), "away": round(float(p[1]), 4), "phase": ml["home"].phase, "source": ml["home"].source_id,
                "method": "power de-vig of the stored moneyline"}
    return None


# ------------------------------------------------------------------ models
def _rates(session: Session, sport: str, competition: str):
    rows = session.execute(select(SportEvent.home_score, SportEvent.away_score).where(
        SportEvent.sport == sport, SportEvent.competition == competition, SportEvent.status == "completed",
        SportEvent.home_score.is_not(None), SportEvent.away_score.is_not(None))).all()
    if len(rows) < 100:
        return None
    hw = sum(h > a for h, a in rows) / len(rows)
    d = sum(h == a for h, a in rows) / len(rows)
    return {"n": len(rows), "H": hw, "D": d, "A": 1 - hw - d}


def _two_way_state(session: Session, sport: str, competition: str) -> dict | None:
    rows = session.execute(select(SportEvent.home, SportEvent.away, SportEvent.home_score, SportEvent.away_score, SportEvent.neutral)
                           .where(SportEvent.sport == sport, SportEvent.competition == competition, SportEvent.status == "completed",
                                  SportEvent.home_score.is_not(None), SportEvent.away_score.is_not(None)).order_by(SportEvent.event_date)).all()
    if len(rows) < 300:
        return None
    r: dict[str, float] = {}
    for h, a, hs, as_, neutral in rows:
        rh, ra = r.get(h, 1500.0), r.get(a, 1500.0)
        exp = 1 / (1 + 10 ** (-(rh - ra + (0 if neutral else 55.0)) / 400))
        s = 1.0 if hs > as_ else (0.5 if hs == as_ else 0.0)
        r[h], r[a] = rh + 20 * (s - exp), ra - 20 * (s - exp)
    return {"ratings": r, "n": len(rows)}


def _football_state(session: Session):
    """Final Elo ratings per (competition, team) plus the logistic mapping, from all completed top-league matches."""
    from sklearn.linear_model import LogisticRegression
    from quant90.models.baselines import elo_history
    from quant90.models.data import load_matches
    df = load_matches(session)
    if len(df) < 2000:
        return None
    frame, ratings = elo_history(df, return_state=True)
    df = df.join(frame)
    m = LogisticRegression(max_iter=1000).fit(((df.elo_home - df.elo_away) / 100.0).to_numpy()[:, None], df.y)
    comps = {c.name: c.id for c in session.execute(select(Competition)).scalars()}
    from quant90.identity.resolve import Resolver
    return {"ratings": ratings, "model": m, "comps": comps, "resolver": Resolver(session), "n": len(df)}


def issue_forecasts(session: Session, horizon_days: int = 7, now: datetime | None = None) -> dict:
    """Record forecasts for scheduled events in the next `horizon_days`. Idempotent: existing records are untouched."""
    now = now or _utcnow()
    from datetime import timedelta
    q = select(SportEvent).where(SportEvent.status == "scheduled", SportEvent.event_date.between(now.date(), now.date() + timedelta(days=horizon_days)),
                                 SportEvent.home.is_not(None), SportEvent.away.is_not(None))
    events = session.execute(q.order_by(SportEvent.event_date)).scalars().all()
    out = {"considered": len(events), "issued": 0, "abstained": 0, "already_recorded": 0, "skipped_not_eligible": 0}
    fb = _football_state(session) if any(e.sport == "football" for e in events) else None
    cache: dict[tuple, object] = {}

    def note(r):
        if r is None:
            out["already_recorded"] += 1
        else:
            out["abstained" if r.probs is None else "issued"] += 1

    for e in events:
        if can_issue(e, now):
            out["skipped_not_eligible"] += 1
            continue
        mk = _market_for(session, e)
        if e.sport in WIN_LOSS:
            key = ("tw", e.sport, e.competition)
            st = cache.setdefault(key, _two_way_state(session, e.sport, e.competition))
            rates = cache.setdefault(("br", e.sport, e.competition), _rates(session, e.sport, e.competition))
            if st and e.home in st["ratings"] and e.away in st["ratings"]:
                rh, ra = st["ratings"][e.home], st["ratings"][e.away]
                ph = 1 / (1 + 10 ** (-(rh - ra + (0 if e.neutral else 55.0)) / 400))
                note(_append(session, e, "elo_two_way", {"home": round(ph, 6), "away": round(1 - ph, 6)}, None, mk,
                             {"rating_home": round(rh, 1), "rating_away": round(ra, 1), "history_events": st["n"]}, now))
            else:
                note(_append(session, e, "elo_two_way", None, "a team has no rating history or the competition has too little history", mk, None, now))
            if rates:
                ph = rates["H"] / (rates["H"] + rates["A"])
                note(_append(session, e, "base_rate", {"home": round(ph, 6), "away": round(1 - ph, 6)}, None, mk, {"history_events": rates["n"]}, now))
        elif e.sport == "football":
            if fb is None:
                note(_append(session, e, "elo_logit", None, "not enough completed matches to fit the model", mk, None, now))
                continue
            cid, th, ta = fb["comps"].get(e.competition), fb["resolver"].lookup("sport_event", e.home), fb["resolver"].lookup("sport_event", e.away)
            kh, ka = (cid, th), (cid, ta)
            if cid is None or th is None or ta is None:
                miss = [n for n, t in ((e.home, th), (e.away, ta)) if t is None]
                note(_append(session, e, "elo_logit", None, f"team name not matched to a rated team: {', '.join(miss)}"[:200] if miss else "competition not rated", mk, None, now))
                continue
            if kh not in fb["ratings"] or ka not in fb["ratings"]:
                note(_append(session, e, "elo_logit", None, "a team has no rating in this competition (for example a newly promoted club)", mk, None, now))
                continue
            rh, ra = fb["ratings"][kh], fb["ratings"][ka]
            P = np.zeros(3)
            P[fb["model"].classes_] = fb["model"].predict_proba(np.array([[(rh - ra) / 100.0]]))[0]
            note(_append(session, e, "elo_logit", {"H": round(float(P[0]), 6), "D": round(float(P[1]), 6), "A": round(float(P[2]), 6)}, None, mk,
                         {"rating_home": round(rh, 1), "rating_away": round(ra, 1), "history_matches": fb["n"],
                          "note": "ratings are as of the last completed match; no season-start regression is applied"}, now))
            rates = cache.setdefault(("br", "football", e.competition), _fb_rates(session, e.competition))
            if rates:
                note(_append(session, e, "base_rate", {"H": round(rates["H"], 6), "D": round(rates["D"], 6), "A": round(rates["A"], 6)}, None, mk,
                             {"history_matches": rates["n"]}, now))
    session.flush()
    return out


def _fb_rates(session: Session, competition: str):
    from quant90.storage.db import Fixture
    rows = session.execute(select(Fixture.fthg, Fixture.ftag).join(Competition, Competition.id == Fixture.competition_id)
                           .where(Competition.name == competition, Fixture.fthg.is_not(None), Fixture.is_demo.is_(False))).all()
    if len(rows) < 500:
        return None
    n = len(rows)
    h, d = sum(a > b for a, b in rows) / n, sum(a == b for a, b in rows) / n
    return {"n": n, "H": h, "D": d, "A": 1 - h - d}


# ------------------------------------------------------------------ scoring
def _outcome(e: SportEvent, keys: tuple[str, ...]) -> str | None:
    if e.status != "completed" or e.home_score is None or e.away_score is None:
        return None
    if e.home_score == e.away_score:
        return "D" if "D" in keys else None  # a tie in a two-way sport is not scored
    return ("H" if "H" in keys else "home") if e.home_score > e.away_score else ("A" if "A" in keys else "away")


def _boot(d: np.ndarray, n: int = 2000, seed: int = 11) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    m = np.array([d[rng.integers(0, len(d), len(d))].mean() for _ in range(n)])
    return float(np.quantile(m, 0.025)), float(np.quantile(m, 0.975))


def evaluate(session: Session) -> dict:
    rows = session.execute(select(ProspectiveForecast).order_by(ProspectiveForecast.seq)).scalars().all()
    events = {e.id: e for e in session.execute(select(SportEvent).where(SportEvent.id.in_({r.event_ref for r in rows}))).scalars()} if rows else {}
    per: dict[str, dict] = {}
    scored: dict[tuple[str, str], tuple[float, float, str, dict | None, float | None]] = {}
    for r in rows:
        m = per.setdefault(r.model, {"model": r.model, "version": r.model_version, "recorded": 0, "abstained": 0, "pending": 0, "scored": 0, "ties_unscored": 0})
        m["recorded"] += 1
        if r.probs is None:
            m["abstained"] += 1
            continue
        e = events.get(r.event_ref)
        out = _outcome(e, tuple(r.probs)) if e else None
        if out is None:
            if e is not None and e.status == "completed":
                m["ties_unscored"] += 1
            else:
                m["pending"] += 1
            continue
        p = r.probs[out]
        ll = -float(np.log(max(p, 1e-12)))
        br = float(sum((q - (1.0 if k == out else 0.0)) ** 2 for k, q in r.probs.items()))
        mk_p = r.market.get(out) if r.market and out in r.market else None
        mk = -float(np.log(max(mk_p, 1e-12))) if mk_p else None
        scored[(r.model, r.event_ref)] = (ll, br, out, r.probs, mk)
        m["scored"] += 1
    base = {ref: v for (mod, ref), v in scored.items() if mod == "base_rate"}
    summary = []
    for name, m in per.items():
        mine = [(ref, v) for (mod, ref), v in scored.items() if mod == name]
        ll = np.array([v[0] for _, v in mine])
        row = dict(m)
        row["log_loss"] = round(float(ll.mean()), 4) if len(ll) else None
        row["brier"] = round(float(np.mean([v[1] for _, v in mine])), 4) if mine else None
        row["verdict"] = f"insufficient: {len(mine)} scored, at least {MIN_SCORED} needed before any comparison is shown"
        if len(mine) >= MIN_SCORED and name != "base_rate":
            d = np.array([v[0] - base[ref][0] for ref, v in mine if ref in base])
            if len(d) >= MIN_SCORED:
                lo, hi = _boot(d)
                row["vs_base_rate"] = {"n": int(len(d)), "mean_log_loss_diff": round(float(d.mean()), 4), "ci95": [round(lo, 4), round(hi, 4)]}
                row["verdict"] = ("worse than the base rate" if lo > 0 else "better than the base rate" if hi < 0 else "no clear difference from the base rate")
            dm = np.array([v[0] - v[4] for _, v in mine if v[4] is not None])
            if len(dm) >= MIN_SCORED:
                lo, hi = _boot(dm)
                row["vs_market"] = {"n": int(len(dm)), "mean_log_loss_diff": round(float(dm.mean()), 4), "ci95": [round(lo, 4), round(hi, 4)],
                                    "note": "positive means the model was less accurate than the market price recorded at issue time"}
        elif name == "base_rate" and len(mine) >= MIN_SCORED:
            row["verdict"] = "reference model"
        summary.append(row)
    ok, n, bad = verify_chain(session)
    abst: dict[str, int] = {}
    for r in rows:
        if r.abstain_reason:
            abst[r.abstain_reason] = abst.get(r.abstain_reason, 0) + 1
    return {"models": summary, "recorded": len(rows), "chain": {"intact": ok, "records": n, "first_bad_seq": bad}, "abstention_reasons": abst,
            "rules": ["Forecasts are recorded before the event and cannot be edited or deleted.",
                      "Every recorded forecast is scored, good or bad. Abstentions are recorded too.",
                      f"No comparison is shown until at least {MIN_SCORED} events are scored; no profit claim is made."]}


def listing(session: Session, limit: int = 60) -> dict:
    up = session.execute(select(ProspectiveForecast).where(ProspectiveForecast.event_date >= date.today())
                         .order_by(ProspectiveForecast.event_date, ProspectiveForecast.seq).limit(limit)).scalars().all()
    def d(r):
        return {"seq": r.seq, "event_ref": r.event_ref, "sport": r.sport, "competition": r.competition, "home": r.home, "away": r.away,
                "event_date": r.event_date.isoformat(), "model": r.model, "issued_at": r.issued_at.isoformat(), "probs": r.probs,
                "abstain_reason": r.abstain_reason, "market": r.market, "hash": r.hash[:12]}
    done = session.execute(select(ProspectiveForecast).where(ProspectiveForecast.event_date < date.today())
                           .order_by(ProspectiveForecast.event_date.desc(), ProspectiveForecast.seq.desc()).limit(limit)).scalars().all()
    ev = {e.id: e for e in session.execute(select(SportEvent).where(SportEvent.id.in_({r.event_ref for r in done}))).scalars()} if done else {}
    past = []
    for r in done:
        x = d(r)
        e = ev.get(r.event_ref)
        x["result"] = f"{e.home_score:g}-{e.away_score:g}" if e is not None and e.status == "completed" and e.home_score is not None else None
        past.append(x)
    return {"upcoming": [d(r) for r in up], "past": past}
