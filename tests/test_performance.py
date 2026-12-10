"""Performance accounting: units, ROI, win rate, periods, sport/kind splits, drawdown, curve and immutability."""
from datetime import date, datetime, timedelta, timezone

import pytest

pytest.importorskip("fastapi")
from sqlalchemy import text  # noqa: E402

from quant90.api import deps, security  # noqa: E402
from quant90.services import publishing as P  # noqa: E402
from quant90.services.tracker import tracker  # noqa: E402

from support_site import db, event, publish  # noqa: E402


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("QUANT90_DB_URL", f"sqlite:///{tmp_path}/p.sqlite")
    monkeypatch.setenv("QUANT90_JWT_SECRET", "x" * 40)
    deps.reset_factory()
    security.limiter.reset()
    from quant90.api.app import create_app
    create_app()


D = date(2026, 3, 2)  # a Monday


def at(day, hour=9):
    return datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc)


def book(s):
    """+2.0 (stake 2 @ 2.0 win), -1.0, void, push, half win 0.5, pending: a mixed, hand-computable ledger."""
    publish(s, event(s, 2, 0, "completed", D), odds=2.0, units=2.0, at=at(D))                        # +2.0 on 2u
    publish(s, event(s, 0, 1, "completed", D + timedelta(1)), odds=2.0, units=1.0, at=at(D + timedelta(1)))  # -1.0
    publish(s, event(s, status="cancelled", day=D + timedelta(2)), at=at(D + timedelta(2)))          # void
    publish(s, event(s, 2, 0, "completed", D + timedelta(8)), market="total", selection="over", line=2.0,
            at=at(D + timedelta(8)))                                                                  # push
    publish(s, event(s, 2, 0, "completed", D + timedelta(9)), market="total", selection="over", line=1.75, odds=2.0, units=1.0,
            at=at(D + timedelta(9)))                                                                  # +0.5 half win
    publish(s, event(s, day=D + timedelta(40)), at=at(D + timedelta(10)))                            # pending
    P.settle_due(s)
    s.commit()


def test_net_units_roi_and_win_rate_follow_the_documented_conventions():
    with db() as s:
        book(s)
        o = tracker(s)["overall"]
        assert o["published"] == 6 and o["pending"] == 1 and o["void"] == 1
        assert o["settled"] == 4                       # void excluded, push included
        assert o["units_profit"] == pytest.approx(2.0 - 1.0 + 0.0 + 0.5)
        assert o["settled_units"] == pytest.approx(2 + 1 + 1 + 1)
        assert o["roi"] == pytest.approx(1.5 / 5)
        assert (o["won"], o["half_won"], o["lost"], o["half_lost"], o["pushes"]) == (1, 1, 1, 0, 1)
        assert o["win_rate"] == pytest.approx((1 + 0.5) / 3)  # push and void excluded


def test_stake_scales_profit_but_losses_are_never_dropped():
    with db() as s:
        publish(s, event(s, 0, 1, "completed", D), odds=3.0, units=4.0, at=at(D))
        P.settle_due(s)
        s.commit()
        o = tracker(s)["overall"]
        assert o["units_profit"] == pytest.approx(-4.0) and o["roi"] == pytest.approx(-1.0) and o["lost"] == 1


def test_periods_sport_and_kind_splits():
    with db() as s:
        book(s)
        publish(s, event(s, 20, 17, "completed", D + timedelta(3), sport="american_football", comp="NFL"), sport="american_football",
                odds=1.9, at=at(D + timedelta(3)))
        a, b = event(s, 2, 0, "completed", D + timedelta(3)), event(s, 1, 0, "completed", D + timedelta(3))
        legs = [{"event_id": x.id, "event_name": "x", "market": "h2h", "selection": "home", "odds": 2.0} for x in (a, b)]
        publish(s, None, kind="parlay", legs=legs, odds=4.0, at=at(D + timedelta(3)))
        P.settle_due(s)
        s.commit()
        t = tracker(s)
        assert {p["period"]: p["units"] for p in t["periods"]["daily"]}[D.isoformat()] == pytest.approx(2.0)
        weeks = {p["period"]: p for p in t["periods"]["weekly"]}
        assert set(weeks) == {"2026-03-02", "2026-03-09"}            # Monday start
        assert t["periods"]["monthly"][0]["period"] == "2026-03"
        assert sum(p["units"] for p in t["periods"]["daily"]) == pytest.approx(t["overall"]["units_profit"])
        assert set(t["by_sport"]) == {"football", "american_football"}
        assert t["by_kind"]["parlay"]["units_profit"] == pytest.approx(3.0)
        assert t["by_kind"]["single"]["settled"] == t["overall"]["settled"] - 1


def test_curve_and_max_drawdown():
    with db() as s:
        for i, (hs, as_) in enumerate([(1, 0), (2, 0), (0, 1), (0, 1), (0, 2), (3, 0)]):   # W W L L L W at odds 2.0
            publish(s, event(s, hs, as_, "completed", D + timedelta(i)), odds=2.0, at=at(D + timedelta(i)))
        P.settle_due(s)
        s.commit()
        t = tracker(s)
        assert [p["units"] for p in t["equity_curve"]] == [1, 2, 1, 0, -1, 0]
        assert t["overall"]["max_drawdown_units"] == pytest.approx(3.0)       # peak 2 to trough -1


def test_all_time_tracker_is_empty_safe_and_makes_no_claim_on_small_samples():
    with db() as s:
        t = tracker(s)
        assert t["overall"]["roi"] is None and t["overall"]["win_rate"] is None and t["equity_curve"] == []
        book(s)
        assert tracker(s)["validation"]["edge_claim_permitted"] is False


def test_ledger_is_append_only_and_tampering_is_detected():
    with db() as s:
        book(s)
        assert P.verify_chain(s)[0]
        for sql in ("UPDATE published_pick SET observed_odds = 9", "DELETE FROM published_pick",
                    "UPDATE pick_settlement SET profit_units = 5", "DELETE FROM pick_settlement"):
            with pytest.raises(Exception):
                s.execute(text(sql))
            s.rollback()
