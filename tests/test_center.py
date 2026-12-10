"""Event centre: unified events, form and head-to-head without look-ahead, VIP-only market/forecast, explicit gaps."""
import hashlib
import time
from datetime import date, datetime, timedelta, timezone

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from quant90.api import deps, security  # noqa: E402
from quant90.api.app import create_app  # noqa: E402
from quant90.services import center as C  # noqa: E402
from quant90.storage.commercial import AppUser, Subscription  # noqa: E402
from quant90.storage.db import Competition, Fixture, PriceObservation, Season, Source, SportEvent, Team, Bookmaker  # noqa: E402

H = {"X-Requested-With": "quant90"}
PW = "correct-horse-battery"
TODAY = date(2026, 5, 20)


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("QUANT90_DB_URL", f"sqlite:///{tmp_path}/c.sqlite")
    monkeypatch.setenv("QUANT90_JWT_SECRET", "x" * 40)
    monkeypatch.delenv("QUANT90_DEMO_MODE", raising=False)
    deps.reset_factory()
    security.limiter.reset()
    C._cache.clear()
    app = create_app()
    with deps.factory()() as s:
        s.add(Source(id="fd", name="fd", kind="dataset", licence="x", terms_status="approved", url=None, live_capable=False))
        comp = Competition(id="c1", code="E0", name="Premier League", country="England", kind="league")
        season = Season(id="s1", competition_id="c1", label="2025/26")
        a, b = Team(id="ta", name="Alpha FC"), Team(id="tb", name="Beta FC")
        s.add_all([comp, season, a, b, Bookmaker(id="pinnacle", name="Pinnacle")])
        s.flush()
        # five earlier meetings, then the match under test, then a LATER result that must never leak into the context
        days = [TODAY - timedelta(days=30 * i) for i in range(6, 0, -1)]
        for i, d in enumerate(days):
            s.add(Fixture(id=f"f{i}", competition_id="c1", season_id="s1", match_date=d, home_team_id="ta" if i % 2 == 0 else "tb",
                          away_team_id="tb" if i % 2 == 0 else "ta", status="completed", fthg=2, ftag=1, result_source_id="fd"))
        s.add(Fixture(id="target", competition_id="c1", season_id="s1", match_date=TODAY, home_team_id="ta", away_team_id="tb",
                      status="completed", fthg=0, ftag=0, result_source_id="fd"))
        s.add(Fixture(id="later", competition_id="c1", season_id="s1", match_date=TODAY + timedelta(days=7), home_team_id="ta",
                      away_team_id="tb", status="completed", fthg=9, ftag=0, result_source_id="fd"))
        for ph, odds in (("pre_match_snapshot", (2.0, 3.5, 4.0)), ("closing", (1.9, 3.6, 4.4))):
            for sel, o in zip("HDA", odds):
                s.add(PriceObservation(fixture_id="target", bookmaker_id="pinnacle", market_key="FT:1X2", selection=sel, odds_decimal=o,
                                       odds_raw=str(o), phase=ph, source_id="fd"))
        s.commit()
    return app


def reg(c, email):
    return c.post("/api/auth/register", headers=H, json={"email": email, "password": PW, "date_of_birth": "1990-05-05",
                                                         "country": "GB", "confirm_age": True, "accept_terms": True})


def test_football_fixtures_appear_in_the_event_centre_and_filters(env):
    c = TestClient(env, base_url="http://testserver")
    r = c.get(f"/api/events?day={TODAY.isoformat()}").json()
    assert [e["id"] for e in r["events"]] == ["fx_target"]
    assert r["events"][0]["home"] == "Alpha FC" and r["events"][0]["competition"] == "Premier League"
    empty = c.get("/api/events?day=2026-01-01").json()
    assert empty["events"] == [] and empty["nearest_days"]["next"]  # an empty day explains where data exists
    assert "Premier League" in c.get("/api/filters").json()["sports"]["football"]


def test_context_uses_only_earlier_matches_and_states_gaps(env):
    c = TestClient(env, base_url="http://testserver")
    ctx = c.get("/api/events/fx_target").json()
    assert ctx["head_to_head"]["n"] == 6 and all(m["date"] < TODAY.isoformat() for m in ctx["head_to_head"]["matches"])
    assert ctx["form"]["home"]["string"] and 9 not in [m["for"] for m in ctx["form"]["home"]["matches"]]  # the later 9-0 never appears
    assert "injuries" in ctx["unavailable"] and "lineups" in ctx["unavailable"]
    assert c.get("/api/events/fx_nope").status_code == 404


def test_market_history_and_forecast_are_vip_only_on_the_server(env):
    c = TestClient(env, base_url="http://testserver")
    assert c.get("/api/events/fx_target/analysis").status_code == 401
    assert reg(c, "free@example.com").status_code in (200, 201)
    assert c.get("/api/events/fx_target/analysis").status_code == 403
    with deps.factory()() as s:
        u = s.query(AppUser).filter_by(email="free@example.com").one()
        sub = s.get(Subscription, u.id)
        sub.plan_code, sub.status, sub.provider = "vip", "active", "manual"
        s.commit()
    v = c.get("/api/events/fx_target/analysis").json()
    rows = v["market_history"]["rows"]
    assert {r["phase"] for r in rows} == {"pre_match_snapshot", "closing"}
    assert abs(sum(rows[0]["implied_fair"].values()) - 1) < 1e-3
    assert v["forecast"]["available"] is False and v["forecast"]["reason"]  # too little history: says so rather than guessing


def test_team_profile_search_and_model_record(env):
    c = TestClient(env, base_url="http://testserver")
    t = c.get("/api/teams/football/Alpha FC").json()
    assert t["matches_on_file"] >= 6 and set(t["record_last_20"]) == {"W", "D", "L"} and "players" in t["unavailable"]
    assert c.get("/api/teams/football/Nobody").status_code == 404
    assert c.get("/api/search?q=alph").json()["teams"][0]["name"] == "Alpha FC"
    assert c.get("/api/search?q=a").json()["teams"] == []
    assert c.get("/api/model-record").json()["available"] is False  # no backtest stored: nothing invented


def test_same_match_from_two_football_sources_is_listed_once(env):
    now = datetime.now(timezone.utc)
    with deps.factory()() as s:
        s.add(Source(id="of", name="of", kind="dataset", licence="x", terms_status="approved", url=None, live_capable=False))
        s.flush()
        for home, away in (("Alpha", "Beta"),):
            s.add(SportEvent(sport="football", competition="Premier League", season="2025/26", event_date=TODAY, home=home, away=away,
                             home_score=0, away_score=0, status="completed", neutral=False, source_id="of", source_key="k1",
                             retrieved_at=now, updated_at=now))
        s.add(SportEvent(sport="football", competition="Premier League", season="2025/26", event_date=TODAY, home="Gamma", away="Delta",
                         home_score=3, away_score=1, status="completed", neutral=False, source_id="of", source_key="k2",
                         retrieved_at=now, updated_at=now))
        s.commit()
    c = TestClient(env, base_url="http://testserver")
    names = sorted(e["home"] for e in c.get(f"/api/events?day={TODAY.isoformat()}").json()["events"])
    assert names == ["Alpha FC", "Gamma"]  # the 0-0 duplicate is dropped, the genuinely different 3-1 stays


def test_model_record_flags_suspicious_identical_scores(env):
    from quant90.storage.db import BacktestRun
    same = {"log_loss": 0.98, "brier": 0.58, "rps": 0.2, "n": 10}
    with deps.factory()() as s:
        s.add(BacktestRun(created_at=datetime.now(timezone.utc), config={"comps": ["E0"], "test_from": "2014/15"},
                          summary={"n_common": 10, "accuracy": {"all": {"a": same, "b": dict(same), "market_close": {**same, "log_loss": 0.95}}},
                                   "vs_market": {"all": {}}, "paper_bets": {}}))
        s.commit()
    r = TestClient(env, base_url="http://testserver").get("/api/model-record").json()
    assert r["available"] and len(r["warnings"]) == 1 and "a, b" in r["warnings"][0]


def test_four_decimal_ties_between_distinct_models_are_not_flagged(env):
    from quant90.storage.db import BacktestRun
    base = {"log_loss": 0.98464, "brier": 0.58620, "rps": 0.2, "n": 10}
    with deps.factory()() as s:
        s.add(BacktestRun(created_at=datetime.now(timezone.utc), config={"comps": ["E0"], "test_from": "2014/15"},
                          summary={"n_common": 10, "accuracy": {"all": {"a": base, "b": {**base, "log_loss": 0.98460, "brier": 0.58625}}},
                                   "vs_market": {"all": {}}, "paper_bets": {}}))
        s.commit()
    assert TestClient(env, base_url="http://testserver").get("/api/model-record").json()["warnings"] == []
