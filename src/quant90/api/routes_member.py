"""Public and member content. VIP content is stripped or refused on the server; the client never decides access."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from quant90.api import security
from quant90.api.deps import get_session, has_vip, optional_user
from quant90.api.settings import HELPLINE_NOTE, get_setting
from quant90.mcp_server import tools as T
from quant90.services import center as C
from quant90.services import prospective as PR
from quant90.services import publishing as P
from quant90.services.tracker import pick_view, tracker
from quant90.storage.commercial import Plan, PublishedPick
from quant90.storage.db import Competition, Fixture, SportEvent
from quant90.storage.commercial import AppUser

router = APIRouter(prefix="/api", tags=["content"], dependencies=[Depends(security.rate_limit("api", 240, 60))])
DEMO = lambda: os.environ.get("QUANT90_DEMO_MODE") == "1"  # noqa: E731


def _tick(session: Session) -> None:
    """Lazy housekeeping: publish due entries and settle finished picks. Both are idempotent."""
    if P.publish_due(session) or P.settle_due(session):
        session.commit()


def event_dict(e: SportEvent) -> dict:
    return {"id": e.id, "sport": e.sport, "competition": e.competition, "season": e.season, "stage": e.stage,
            "date": e.event_date.isoformat(), "start_local": e.start_local, "start_tz": e.start_tz, "name": e.name,
            "home": e.home, "away": e.away, "home_score": e.home_score, "away_score": e.away_score, "status": e.status,
            "source": e.source_id, "retrieved_at": e.retrieved_at.isoformat(),
            "freshness": "historical" if e.status == "completed" else "scheduled_not_live"}


@router.get("/config")
def config(session: Session = Depends(get_session)):
    plans = [{"code": p.code, "name": p.name, "price_cents": p.price_cents, "currency": p.currency, "interval": p.interval}
             for p in session.execute(select(Plan).where(Plan.active.is_(True)).order_by(Plan.price_cents)).scalars()]
    return {"site_name": get_setting(session, "site_name"), "plans": plans, "min_age": get_setting(session, "min_age"),
            "payments_enabled": bool(get_setting(session, "payments_enabled")),
            "paid_content_enabled": bool(get_setting(session, "paid_content_enabled")),
            "registration_open": bool(get_setting(session, "registration_open")), "demo_mode": DEMO(),
            "helpline": HELPLINE_NOTE}


@router.get("/filters")
def filters(session: Session = Depends(get_session)):
    lo, hi = date.today() - timedelta(days=400), date.today() + timedelta(days=60)
    rows = session.execute(select(SportEvent.sport, SportEvent.competition).where(SportEvent.event_date.between(lo, hi))
                           .distinct().order_by(SportEvent.sport, SportEvent.competition)).all()
    out: dict[str, list[str]] = {}
    for s, c in rows:
        out.setdefault(s, []).append(c)
    fb = [n for (n,) in session.execute(select(Competition.name).join(Fixture, Fixture.competition_id == Competition.id)
                                        .where(Fixture.match_date.between(lo, hi)).distinct().order_by(Competition.name)).all()]
    if fb:
        out["football"] = sorted(set(out.get("football", [])) | set(fb))
    return {"sports": out}


def _nearest_days(session: Session, d0: date) -> dict:
    """Closest earlier and later dates that have any event, so an empty day is explained rather than blank."""
    prev = [x for x in (session.scalar(select(func.max(SportEvent.event_date)).where(SportEvent.event_date < d0)),
                        session.scalar(select(func.max(Fixture.match_date)).where(Fixture.match_date < d0, Fixture.is_demo.is_(False)))) if x]
    nxt = [x for x in (session.scalar(select(func.min(SportEvent.event_date)).where(SportEvent.event_date > d0)),
                       session.scalar(select(func.min(Fixture.match_date)).where(Fixture.match_date > d0, Fixture.is_demo.is_(False)))) if x]
    return {"previous": max(prev).isoformat() if prev else None, "next": min(nxt).isoformat() if nxt else None}


@router.get("/events")
def events(day: date | None = None, date_to: date | None = None, sport: str | None = None, competition: str | None = None,
           status: str | None = None, limit: int = Query(400, le=800), session: Session = Depends(get_session)):
    """Scores and fixtures. Free for everyone; results are delayed or historical, never live."""
    d0 = day or date.today()
    rows = C.list_events(session, d0, date_to or d0, sport, competition, status, DEMO(), limit)
    return {"date": d0.isoformat(), "events": rows, "count": len(rows), "nearest_days": _nearest_days(session, d0) if not rows else None,
            "data_mode": "Scheduled polling; scores are delayed or historical, never live."}


@router.get("/events/{event_id}")
def event_basic(event_id: str, session: Session = Depends(get_session)):
    """Facts only: result, team statistics, recent form and head-to-head. Free."""
    ctx = C.public_context(session, event_id, DEMO())
    if ctx is None:
        raise HTTPException(404, "event not found")
    ctx["vip_analysis_available"] = True
    return ctx


@router.get("/events/{event_id}/analysis")
def event_analysis(event_id: str, user: AppUser | None = Depends(optional_user), session: Session = Depends(get_session)):
    """Historical market comparison and the forecast explanation. VIP only, enforced here."""
    if not has_vip(session, user):
        raise HTTPException(403 if user else 401, "VIP membership required")
    ctx = C.vip_context(session, event_id, DEMO())
    if ctx is None:
        raise HTTPException(404, "event not found")
    return ctx | {"note": "Observed prices are separate from model estimates. A model estimate is never a recommendation."}


@router.get("/teams/{sport}/{name}")
def team(sport: str, name: str, session: Session = Depends(get_session)):
    prof = C.team_profile(session, sport, name, DEMO())
    if prof is None:
        raise HTTPException(404, "no results on file for this team")
    return prof


@router.get("/search")
def search(q: str = Query("", max_length=60), session: Session = Depends(get_session)):
    return {"teams": C.search_teams(session, q)}


@router.get("/prospective")
def prospective(session: Session = Depends(get_session)):
    """Forecasts recorded before events, and their scores after settlement. Public, including every unsuccessful result."""
    return PR.evaluate(session) | PR.listing(session)


@router.get("/model-record")
def model_record(session: Session = Depends(get_session)):
    """The model-versus-market evaluation, negative results included. Public by design."""
    return C.model_record(session)


def _filters(range: str | None, date_from: date | None, date_to: date | None, basis: str, sport, competition, tier, kind,
             methodology) -> dict:
    from quant90.services.tracker import range_for
    start, end = (date_from, date_to)
    if range and range != "custom":
        if range not in ("today", "yesterday", "week", "last_week", "month", "last_month", "year", "all"):
            raise HTTPException(422, "unknown range")
        start, end = range_for(range)
    if basis not in ("event", "published", "settled"):
        raise HTTPException(422, "basis must be event, published or settled")
    return {"start": start, "end": end, "basis": basis, "sport": sport, "competition": competition, "tier": tier, "kind": kind,
            "methodology": methodology}


@router.get("/tracker")
def public_tracker(range: str | None = None, date_from: date | None = None, date_to: date | None = None, basis: str = "event",
                   sport: str | None = None, competition: str | None = None, tier: str | None = None, kind: str | None = None,
                   methodology: str | None = None, session: Session = Depends(get_session)):
    """Public performance record. Aggregates only: no restricted content. Settled figures never include pending plays."""
    _tick(session)
    f = _filters(range, date_from, date_to, basis, sport, competition, tier, kind, methodology)
    return tracker(session, include_demo=DEMO(), filters=f)


def _csv_cell(v) -> str:
    t = "" if v is None else str(v)
    if t[:1] in ("=", "+", "-", "@", "\t", "\r"):
        t = "'" + t  # neutralise spreadsheet formula injection
    return '"' + t.replace('"', '""') + '"'


@router.get("/export.csv")
def export_csv(user: AppUser | None = Depends(optional_user), session: Session = Depends(get_session)):
    """Historical record export. Free viewers get free entries only; VIP and admins get everything they may read."""
    from fastapi.responses import Response
    vip = has_vip(session, user)
    q = select(PublishedPick).order_by(PublishedPick.seq)
    if not DEMO():
        q = q.where(PublishedPick.is_demo.is_(False))
    cols = ["seq", "published_at", "event_date", "sport", "competition", "type", "access", "event", "selection", "odds", "units",
            "status", "net_units", "settled_at", "demo"]
    lines = [",".join(cols)]
    for p in session.execute(q).scalars():
        if p.tier == "vip" and not vip:
            continue
        v = pick_view(session, p, detail=False)
        st = v["settlement"]
        lines.append(",".join(_csv_cell(x) for x in [p.seq, v["published_at"], v["event_date"], p.sport, p.competition, p.kind, p.tier,
                                                     p.event_name, v["title"], v["odds"], v["units"], v["status"]["status"],
                                                     st.get("net_units"), st.get("settled_at"), p.is_demo]))
    return Response("\n".join(lines) + "\n", media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=quant90-record.csv"})


@router.get("/picks")
def picks(kind: str | None = None, sport: str | None = None, competition: str | None = None, date_from: date | None = None,
          date_to: date | None = None, settled: bool | None = None, scope: str | None = None, search: str | None = Query(None, alias="q"), status: str | None = None, tier: str | None = None, limit: int = Query(100, le=300), offset: int = 0,
          user: AppUser | None = Depends(optional_user), session: Session = Depends(get_session)):
    _tick(session)
    vip = has_vip(session, user)
    q = select(PublishedPick)
    if not DEMO():
        q = q.where(PublishedPick.is_demo.is_(False))
    for col, val in ((PublishedPick.kind, kind), (PublishedPick.sport, sport), (PublishedPick.competition, competition),
                     (PublishedPick.tier, tier)):
        if val:
            q = q.where(col == val)
    if date_from:
        q = q.where(func.date(PublishedPick.published_at) >= date_from.isoformat())
    if date_to:
        q = q.where(func.date(PublishedPick.published_at) <= date_to.isoformat())
    rows = session.execute(q.order_by(PublishedPick.published_at.desc()).limit(limit).offset(offset)).scalars().all()
    out = []
    for p in rows:
        if p.tier == "vip" and not vip:
            out.append({"id": p.id, "seq": p.seq, "kind": p.kind, "tier": "vip", "sport": p.sport, "competition": p.competition,
                        "published_at": p.published_at.isoformat(), "is_demo": p.is_demo, "locked": True})
        else:
            v = pick_view(session, p, detail=True)
            if settled is not None and (v["settlement"]["outcome"] != "pending") != settled:
                continue
            if status and v["status"]["status"] != status:
                continue
            if search and search.lower() not in f"{v['event_name']} {v['title']} {p.competition}".lower():
                continue
            if scope == "today":
                d = datetime.now(timezone.utc).date()
                if not (v["settlement"]["outcome"] == "pending" or v["event_date"] == d.isoformat()
                        or p.published_at.date() == d):
                    continue
            out.append(v | {"locked": False})
    return {"picks": out, "count": len(out), "vip_access": vip, "demo": DEMO(),
            "note": "Selections are published research, not instructions. Past results do not predict future results."}


@router.get("/picks/{pick_id}")
def pick_detail(pick_id: str, user: AppUser | None = Depends(optional_user), session: Session = Depends(get_session)):
    p = session.get(PublishedPick, pick_id)
    if p is None or (p.is_demo and not DEMO()):
        raise HTTPException(404, "not found")
    if p.tier == "vip" and not has_vip(session, user):
        raise HTTPException(403 if user else 401, "VIP membership required")
    return pick_view(session, p, detail=True)


@router.get("/results")
def results(sport: str | None = None, competition: str | None = None, date_from: date | None = None, date_to: date | None = None,
            status: str | None = None, search: str | None = Query(None, alias="q"), tier: str | None = None, limit: int = Query(100, le=300),
            user: AppUser | None = Depends(optional_user), session: Session = Depends(get_session)):
    return picks(None, sport, competition, date_from, date_to, True, None, search, status, tier, limit, 0, user, session)
