"""Shared helpers for settlement and performance tests (temporary database, no network)."""
import time
from datetime import date, datetime, timezone

from quant90.api import deps, security
from quant90.services import publishing as P
from quant90.storage.commercial import AppUser, ResearchEntry
from quant90.storage.db import Source, SportEvent

PW = "correct-horse-battery"


def db():
    return deps.factory()()


def admin(s) -> AppUser:
    u = s.query(AppUser).filter_by(email="a@example.com").first()
    if u:
        return u
    now = datetime.now(timezone.utc)
    u = AppUser(email="a@example.com", password_hash=security.hash_password(PW), role="admin", date_of_birth=date(1980, 1, 1),
                country="GB", age_confirmed_at=now, terms_accepted_at=now, created_at=now)
    s.add(u)
    s.flush()
    return u


def event(s, hs=None, as_=None, status="scheduled", day=None, sport="football", comp="Premier League"):
    if s.get(Source, "nflverse") is None:
        s.add(Source(id="nflverse", name="nflverse", kind="dataset", licence="x", terms_status="approved", url=None, live_capable=False))
        s.flush()
    now = datetime.now(timezone.utc)
    e = SportEvent(sport=sport, competition=comp, season="2026/27", event_date=day or date.today(), home=f"Home{time.time_ns()}", away="Away",
                   home_score=hs, away_score=as_, status=status, neutral=False, source_id="nflverse", source_key=f"k{time.time_ns()}",
                   retrieved_at=now, updated_at=now)
    s.add(e)
    s.flush()
    return e


def publish(s, ev=None, *, market="h2h", selection="home", line=None, odds=2.0, units=1.0, tier="free", kind="pick", legs=None,
            at=None, sport="football", title=None):
    a = admin(s)
    now = datetime.now(timezone.utc)
    e = ResearchEntry(kind=kind, title=title or "Home to win", event_id=ev.id if ev else None, sport=sport, competition="Premier League",
                      event_name="Home v Away", market="parlay" if kind == "parlay" else market, selection=selection, line=line,
                      units=units, observed_odds=odds, odds_source="book", odds_captured_at=now, legs=legs, tier=tier,
                      status="draft", created_by=a.id, created_at=now, updated_at=now, rationale="", sources=[])
    s.add(e)
    s.flush()
    P.approve(s, e.id, a)
    return P.publish(s, e.id, a, at)
