"""Demonstration content for local previews and screenshots. EVERYTHING created here is flagged is_demo and
labelled 'DEMO' in the interface. Demo picks are NOT real selections and their results are NOT a track record.
Events, closing odds and final scores come from the real stored data (nflverse), so the mechanics (settlement,
tracker, closing-line comparison) are exercised end to end; the choice of side is arbitrary (always the home team
in alternate games), which is stated in every rationale."""
from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from quant90.api import security
from quant90.api.settings import seed_plans
from quant90.core.odds import devig
from quant90.services import publishing as P
from quant90.storage.commercial import AppUser, ResearchEntry, Subscription
from quant90.storage.db import SportEvent, SportEventLine

DEMO_NOTE = "DEMO ENTRY. Not a real selection. The side was chosen mechanically to exercise the platform."


def _user(session: Session, email: str, role: str, vip: bool, password: str) -> AppUser:
    u = session.execute(select(AppUser).where(AppUser.email == email)).scalar()
    now = datetime.now(timezone.utc)
    if u is None:
        u = AppUser(email=email, password_hash=security.hash_password(password), role=role, display_name=email.split("@")[0],
                    date_of_birth=date(1990, 1, 1), country="GB", age_confirmed_at=now, terms_accepted_at=now, created_at=now)
        session.add(u)
        session.flush()
        session.add(Subscription(user_id=u.id, plan_code="vip" if vip else "free", status="active" if vip else "none",
                                 provider="manual" if vip else "none", updated_at=now))
    return u


def seed_demo(session: Session, n_settled: int = 36) -> dict:
    seed_plans(session)
    creds = {k: secrets.token_urlsafe(14) for k in ("admin", "free", "vip")}
    admin = _user(session, "demo-admin@quant90.invalid", "admin", True, creds["admin"])
    _user(session, "demo-free@quant90.invalid", "member", False, creds["free"])
    _user(session, "demo-vip@quant90.invalid", "member", True, creds["vip"])
    now = datetime.now(timezone.utc)
    rows = session.execute(
        select(SportEvent).join(SportEventLine, SportEventLine.event_id == SportEvent.id)
        .where(SportEvent.competition == "NFL", SportEvent.status == "completed", SportEventLine.market == "moneyline",
               SportEventLine.phase == "closing").distinct().order_by(SportEvent.event_date.desc()).limit(n_settled)).scalars().all()
    made = 0
    for i, ev in enumerate(reversed(rows)):
        ml = {l.selection: l.odds_decimal for l in session.execute(
            select(SportEventLine).where(SportEventLine.event_id == ev.id, SportEventLine.market == "moneyline",
                                         SportEventLine.phase == "closing")).scalars()}
        if not {"home", "away"} <= ml.keys():
            continue
        side = "home" if i % 2 == 0 else "away"
        fair = devig([ml["home"], ml["away"]], "power")[0 if side == "home" else 1]
        e = ResearchEntry(kind="pick", title=f"DEMO: {ev.away} at {ev.home}, moneyline {side}", event_id=ev.id, sport=ev.sport,
                          competition=ev.competition, event_name=f"{ev.away} at {ev.home}", start_time=ev.start_local,
                          market="h2h", selection=side, units=[1.0, 1.0, 2.0, 0.5, 1.0, 1.5][i % 6], observed_odds=ml[side], odds_source="nflverse (closing line)",
                          odds_captured_at=datetime.combine(ev.event_date, datetime.min.time(), timezone.utc),
                          model_name="market_implied (demo)", model_prob=float(fair), prob_low=float(fair) - 0.06,
                          prob_high=float(fair) + 0.06, rationale=DEMO_NOTE + " The probability shown is the de-vigged market "
                          "price, not a model edge.", stats=[{"label": "Closing moneyline (home)", "value": ml["home"],
                                                              "source": "nflverse"}], sources=["nflverse"],
                          tier="free" if i % 3 == 0 else "vip", status="draft", is_demo=True, created_by=admin.id, created_at=now,
                          updated_at=now, validation_note="Demo only. No out-of-sample validation exists for this entry.")
        session.add(e)
        session.flush()
        P.approve(session, e.id, admin)
        pub = datetime.combine(ev.event_date, datetime.min.time(), timezone.utc) - timedelta(hours=20)
        P.publish(session, e.id, admin, pub)
        made += 1
    session.flush()
    # one demo parlay across two settled games
    legs = []
    for ev in rows[:2]:
        ml = {l.selection: l.odds_decimal for l in session.execute(select(SportEventLine).where(
            SportEventLine.event_id == ev.id, SportEventLine.market == "moneyline", SportEventLine.phase == "closing")).scalars()}
        if "home" in ml:
            legs.append({"event_id": ev.id, "event_name": f"{ev.away} at {ev.home}", "market": "h2h", "selection": "home",
                         "odds": ml["home"]})
    if len(legs) == 2:
        e = ResearchEntry(kind="parlay", title="DEMO: two-leg combined-market example", sport="american_football",
                          competition="NFL", event_name="Two-leg combination", market="parlay", legs=legs,
                          observed_odds=P.combined_odds(legs), odds_source="nflverse (closing lines)",
                          odds_captured_at=now - timedelta(days=30), rationale=DEMO_NOTE + " Legs are independent games; the "
                          "combined price is the product of leg prices, so the bookmaker margin compounds.",
                          sources=["nflverse"], tier="vip", status="draft", is_demo=True, created_by=admin.id, created_at=now,
                          updated_at=now)
        session.add(e)
        session.flush()
        P.approve(session, e.id, admin)
        P.publish(session, e.id, admin, now - timedelta(days=29))
    # open plays on real upcoming events so the "Today" page has content; the price is illustrative and labelled
    ups = session.execute(select(SportEvent).where(SportEvent.status == "scheduled", SportEvent.event_date >= date.today(),
                                                   SportEvent.home.is_not(None)).order_by(SportEvent.event_date).limit(6)).scalars().all()
    for j, ev in enumerate(ups[:4]):
        side = "home" if j % 2 == 0 else "away"
        e = ResearchEntry(kind="pick", title=f"DEMO: {ev.home if side == 'home' else ev.away} to win", event_id=ev.id, sport=ev.sport,
                          competition=ev.competition, event_name=f"{ev.home} v {ev.away}", start_time=ev.start_local, market="h2h",
                          selection=side, units=[1.0, 2.0, 1.0, 0.5][j], observed_odds=[1.91, 2.2, 1.77, 2.5][j],
                          odds_source="demo (illustrative price, not a real quote)", odds_captured_at=now,
                          rationale=(DEMO_NOTE + " The price is illustrative." if j % 2 == 0 else ""), sources=["stored fixture"] if j % 2 == 0 else [],
                          tier="free" if j in (0, 3) else "vip", status="draft", is_demo=True, created_by=admin.id, created_at=now,
                          updated_at=now)
        session.add(e)
        session.flush()
        P.approve(session, e.id, admin)
        P.publish(session, e.id, admin, now - timedelta(minutes=30 * (j + 1)))
    if len(ups) >= 2 and rows:
        legs = []
        done = rows[0]
        ml = {l.selection: l.odds_decimal for l in session.execute(select(SportEventLine).where(
            SportEventLine.event_id == done.id, SportEventLine.market == "moneyline", SportEventLine.phase == "closing")).scalars()}
        if "home" in ml:
            legs.append({"event_id": done.id, "event_name": f"{done.away} at {done.home}", "market": "h2h", "selection": "home", "odds": ml["home"]})
            legs.append({"event_id": ups[-1].id, "event_name": f"{ups[-1].home} v {ups[-1].away}", "market": "h2h", "selection": "home", "odds": 1.85})
            e = ResearchEntry(kind="parlay", title="DEMO: two-leg parlay, one leg still to play", sport=done.sport, competition=done.competition,
                              event_name="Two-leg combination", market="parlay", legs=legs, units=1.0, observed_odds=P.combined_odds(legs),
                              odds_source="demo (illustrative)", odds_captured_at=now, rationale=DEMO_NOTE, sources=["stored fixtures"],
                              tier="vip", status="draft", is_demo=True, created_by=admin.id, created_at=now, updated_at=now)
            session.add(e)
            session.flush()
            P.approve(session, e.id, admin)
            P.publish(session, e.id, admin, now - timedelta(hours=1))
    # upcoming scheduled event, as a draft awaiting approval and one approved/scheduled
    up = session.execute(select(SportEvent).where(SportEvent.status == "scheduled", SportEvent.event_date >= date.today())
                         .order_by(SportEvent.event_date).limit(2)).scalars().all()
    for j, ev in enumerate(up):
        e = ResearchEntry(kind="research", title=f"DEMO: preview of {ev.home} v {ev.away}", event_id=ev.id, sport=ev.sport,
                          competition=ev.competition, event_name=f"{ev.home} v {ev.away}", start_time=ev.start_local,
                          rationale=DEMO_NOTE + " Fixture and kick-off are real stored data.", sources=[ev.source_id],
                          tier="free", status="in_review" if j == 0 else "draft", is_demo=True, created_by=admin.id,
                          created_at=now, updated_at=now)
        session.add(e)
    P.settle_due(session)
    session.commit()
    return {"settled_demo_picks": made, "credentials": creds}
