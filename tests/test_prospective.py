"""Prospective paper testing: forecasts are locked before events, never edited, and every one is scored later."""
import time
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from quant90.api import deps
from quant90.services import prospective as PR
from quant90.storage.db import Source, SportEvent, SportEventLine, init_db

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


@pytest.fixture()
def S(tmp_path, monkeypatch):
    monkeypatch.setenv("QUANT90_DB_URL", f"sqlite:///{tmp_path}/p.sqlite")
    deps.reset_factory()
    with deps.factory()() as s:
        s.add(Source(id="t", name="t", kind="dataset", licence="x", terms_status="approved", url=None, live_capable=False))
        s.flush()
        i = 0
        # 400 completed games between 8 teams give the model history
        teams = [f"T{k}" for k in range(8)]
        for n in range(400):
            h, a = teams[n % 8], teams[(n * 3 + 1) % 8]
            if h == a:
                a = teams[(n + 1) % 8]
            s.add(SportEvent(sport="basketball", competition="NBA", season="2025", event_date=date(2025, 1, 1) + timedelta(days=n // 4),
                             home=h, away=a, home_score=100 + (n % 7), away_score=95 + (n % 5), status="completed", neutral=False,
                             source_id="t", source_key=f"h{n}", retrieved_at=NOW, updated_at=NOW))
        s.commit()
        yield s


def add_future(s, n=40, start_after_hours=48, tz=None):
    ids = []
    for k in range(n):
        e = SportEvent(sport="basketball", competition="NBA", season="2026", event_date=(NOW + timedelta(hours=start_after_hours)).date(),
                       home=f"T{k % 8}", away=f"T{(k + 1) % 8}", status="scheduled", neutral=False, source_id="t", source_key=f"f{time.time_ns()}{k}",
                       start_local="19:00" if tz else None, start_tz=tz, retrieved_at=NOW, updated_at=NOW)
        s.add(e)
        s.flush()
        ids.append(e.id)
    s.commit()
    return ids


def test_forecasts_are_locked_idempotent_and_chained(S):
    add_future(S, 5)
    r1 = PR.issue_forecasts(S, now=NOW)
    S.commit()
    assert r1["issued"] == 10  # elo and base rate for each event
    r2 = PR.issue_forecasts(S, now=NOW + timedelta(hours=1))
    assert r2["issued"] == 0 and r2["already_recorded"] == 10  # never overwritten, never re-forecast with later information
    assert PR.verify_chain(S) == (True, 10, None)
    with pytest.raises(Exception):
        S.execute(text("UPDATE prospective_forecast SET probs = '{}' WHERE seq = 1"))
    S.rollback()
    with pytest.raises(Exception):
        S.execute(text("DELETE FROM prospective_forecast"))
    S.rollback()


def test_cannot_forecast_a_started_or_finished_event(S):
    ids = add_future(S, 2, tz="UTC")
    e = S.get(SportEvent, ids[0])
    late = datetime.combine(e.event_date, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=20)
    with pytest.raises(ValueError):
        PR._append(S, e, "base_rate", {"home": 0.5, "away": 0.5}, None, None, None, late)  # kick-off 19:00 UTC has passed
    e.status, e.home_score, e.away_score = "completed", 100.0, 90.0
    with pytest.raises(ValueError):
        PR._append(S, e, "base_rate", {"home": 0.5, "away": 0.5}, None, None, None, NOW)


def test_abstentions_are_recorded_not_skipped(S):
    S.add(SportEvent(sport="basketball", competition="NBA", season="2026", event_date=(NOW + timedelta(days=2)).date(), home="Newbie", away="T1",
                     status="scheduled", neutral=False, source_id="t", source_key="nb", retrieved_at=NOW, updated_at=NOW))
    S.commit()
    PR.issue_forecasts(S, now=NOW)
    ev = PR.evaluate(S)
    m = {x["model"]: x for x in ev["models"]}
    assert m["elo_two_way"]["abstained"] == 1 and "no rating history" in list(ev["abstention_reasons"])[0]


def test_scoring_waits_for_30_events_and_includes_losses(S):
    ids = add_future(S, 40)
    PR.issue_forecasts(S, now=NOW)
    S.commit()
    assert all("insufficient" in m["verdict"] for m in PR.evaluate(S)["models"])  # all pending: no score, no claim
    for k, i in enumerate(ids):
        e = S.get(SportEvent, i)
        e.status, e.home_score, e.away_score = "completed", (90.0 if k % 2 else 110.0), 100.0  # half the home sides lose
    S.commit()
    ev = PR.evaluate(S)
    elo = next(m for m in ev["models"] if m["model"] == "elo_two_way")
    assert elo["scored"] == 40 and elo["pending"] == 0 and elo["log_loss"] > 0
    assert "vs_base_rate" in elo and elo["vs_base_rate"]["n"] == 40 and len(elo["vs_base_rate"]["ci95"]) == 2
    assert elo["verdict"] != "insufficient"  # a verdict exists, and it is a statement about the data, not a profit claim
    assert ev["chain"]["intact"]


def test_market_price_at_issue_time_is_recorded_and_compared(S):
    ids = add_future(S, 40)
    for i in ids:
        for sel, o in (("home", 1.8), ("away", 2.1)):
            S.add(SportEventLine(event_id=i, market="moneyline", selection=sel, odds_decimal=o, phase="snapshot_test", source_id="t"))
    S.commit()
    PR.issue_forecasts(S, now=NOW)
    S.commit()
    for k, i in enumerate(ids):
        e = S.get(SportEvent, i)
        e.status, e.home_score, e.away_score = "completed", (110.0 if k % 3 else 90.0), 100.0
    S.commit()
    elo = next(m for m in PR.evaluate(S)["models"] if m["model"] == "elo_two_way")
    assert elo["vs_market"]["n"] == 40 and "less accurate than the market" in elo["vs_market"]["note"]


def test_chain_detects_tampering(S):
    add_future(S, 3)
    PR.issue_forecasts(S, now=NOW)
    S.commit()
    S.execute(text("DROP TRIGGER prospective_forecast_no_update"))  # someone with direct database access
    S.execute(text("UPDATE prospective_forecast SET probs = '{\"home\": 0.99, \"away\": 0.01}' WHERE seq = 2"))
    S.commit()
    ok, n, bad = PR.verify_chain(S)
    assert not ok and bad == 2
