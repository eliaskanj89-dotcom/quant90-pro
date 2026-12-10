"""Data-rights gate, lifecycle, disputes and conflicts, idempotent settlement, report ranges/filters, CSV export,
and independent re-computation of the accounting."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from quant90.api import deps, security  # noqa: E402
from quant90.services import publishing as P  # noqa: E402
from quant90.services import rights  # noqa: E402
from quant90.services.tracker import range_for, tracker  # noqa: E402
from quant90.storage.commercial import AppUser, PickSettlement, ResearchEntry  # noqa: E402
from quant90.storage.db import Source, SportEvent  # noqa: E402
from support_site import admin, db, event, publish  # noqa: E402

H = {"X-Requested-With": "quant90"}


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("QUANT90_DB_URL", f"sqlite:///{tmp_path}/f.sqlite")
    monkeypatch.setenv("QUANT90_JWT_SECRET", "x" * 40)
    monkeypatch.delenv("QUANT90_DEMO_MODE", raising=False)
    deps.reset_factory()
    security.limiter.reset()
    from quant90.api.app import create_app
    app = create_app()
    return app


def test_unknown_restricted_and_pending_sources_cannot_feed_commercial_output():
    with db() as s:
        for sid in ("football_data_uk", "statsbomb_open", "not_in_registry"):
            if s.get(Source, sid) is None:
                s.add(Source(id=sid, name=sid, kind="dataset", licence="x", terms_status="approved", url=None, live_capable=False))
        s.flush()
        ev = event(s, 1, 0, "completed")
        ev.source_id = "football_data_uk"
        s.flush()
        a = admin(s)
        now = datetime.now(timezone.utc)
        e = ResearchEntry(kind="pick", title="x", event_id=ev.id, sport="football", competition="PL", event_name="a v b", market="h2h",
                          selection="home", units=1, observed_odds=2.0, odds_source="b", odds_captured_at=now, tier="free",
                          status="draft", created_by=a.id, created_at=now, updated_at=now, sources=[])
        s.add(e)
        s.flush()
        assert any("pending" in p for p in P.compliance_problems(e, s))
        with pytest.raises(P.PublishError):
            P.approve(s, e.id, a)
        ev.source_id = "not_in_registry"
        assert any("unknown" in p for p in P.compliance_problems(e, s))
        ev.source_id = "statsbomb_open"
        assert any("research_only" in p for p in P.compliance_problems(e, s))
        ev.source_id = "nflverse"
        assert P.compliance_problems(e, s) == []
        assert rights.rights_for("nflverse").status == "permitted_conditions" and not rights.commercial_ok(None)


def test_lifecycle_states_and_derived_post_publication_states():
    with db() as s:
        a = admin(s)
        pick = publish(s, event(s, 2, 0, "completed"))
        e = s.query(ResearchEntry).filter_by(published_pick_id=pick.id).one()
        assert P.lifecycle_of(s, e) == "pending_settlement"
        P.settle_due(s)
        assert P.lifecycle_of(s, e) == "settled"
        P.correct_settlement(s, pick.id, a, "void", "league voided the match")
        assert P.lifecycle_of(s, e) == "corrected"
        now = datetime.now(timezone.utc)
        d = ResearchEntry(kind="pick", title="t", sport="football", competition="c", event_name="e", status="draft", units=1,
                          created_by=a.id, created_at=now, updated_at=now)
        s.add(d)
        s.flush()
        assert P.set_state(s, d.id, a, "research_pending").status == "research_pending"
        assert P.set_state(s, d.id, a, "data_incomplete").status == "data_incomplete"
        assert P.submit_for_review(s, d.id, a).status == "in_review" and P.lifecycle_of(s, d) == "awaiting_review"


def test_settlement_job_is_idempotent_and_the_database_refuses_a_second_automatic_row():
    with db() as s:
        p = publish(s, event(s, 2, 0, "completed"), odds=2.0)
        assert P.settle_due(s) == 1 and P.settle_due(s) == 0 and P.settle_due(s) == 0
        s.commit()
        assert tracker(s)["overall"]["units_profit"] == pytest.approx(1.0)
        with pytest.raises(Exception):
            s.add(PickSettlement(seq=99, pick_id=p.id, outcome="win", profit_units=1.0, settled_at=datetime.now(timezone.utc), settled_by="auto"))
            s.flush()
        s.rollback()


def test_settlement_evidence_is_stored_and_a_changed_source_result_raises_a_dispute():
    with db() as s:
        ev = event(s, 1, 0, "completed")
        p = publish(s, ev)
        P.settle_due(s)
        st = P.current_settlement(s, p.id)
        evd = st.result_detail["evidence"]
        assert evd["source_id"] == "nflverse" and evd["rules_version"] == P.RULES_VERSION and "Moneyline" in evd["rule"]
        assert P.disputes(s) == []
        ev.home_score, ev.away_score = 0, 1  # the provider restates the result
        s.flush()
        d = P.disputes(s)
        assert len(d) == 1 and d[0]["ledger_outcome"] == "win" and "loss" in d[0]["reason"]
        assert P.pick_status(s, p)["status"] == "disputed"
        P.correct_settlement(s, p.id, admin(s), "loss", "provider restated the score")
        assert P.disputes(s) == [] and P.pick_status(s, p)["status"] == "loss"


def test_conflicting_scores_across_sources_go_to_review():
    with db() as s:
        ev = event(s, 2, 1, "completed")
        s.add(Source(id="other", name="o", kind="dataset", licence="x", terms_status="approved", url=None, live_capable=False))
        s.flush()
        dup = SportEvent(sport=ev.sport, competition=ev.competition, season=ev.season, event_date=ev.event_date, home=ev.home, away=ev.away,
                         home_score=1, away_score=2, status="completed", neutral=False, source_id="other", source_key="dupe",
                         retrieved_at=ev.retrieved_at, updated_at=ev.updated_at)
        s.add(dup)
        s.flush()
        p = publish(s, ev)
        P.settle_due(s)
        assert P.current_settlement(s, p.id) is None
        assert any("conflicting" in r for q in P.review_queue(s) for r in q["reasons"])


def test_ranges_filters_and_independent_accounting_check():
    t = date(2026, 12, 10)  # Thursday
    assert range_for("week", t) == (date(2026, 12, 7), t) and range_for("last_week", t) == (date(2026, 11, 30), date(2026, 12, 6))
    assert range_for("last_month", t) == (date(2026, 11, 1), date(2026, 11, 30)) and range_for("yesterday", t)[0] == date(2026, 12, 9)
    with db() as s:
        spec = [(2, 0, 2.0, 2.0, "free"), (0, 1, 1.9, 1.0, "vip"), (3, 0, 1.5, 3.0, "vip"), (0, 0, 3.0, 1.0, "free")]
        for i, (h, a, odds, u, tier) in enumerate(spec):
            d = date.today() - timedelta(days=i + 1)
            publish(s, event(s, h, a, "completed", d), odds=odds, units=u, tier=tier, at=datetime.combine(d, datetime.min.time(), timezone.utc))
        P.settle_due(s)
        s.commit()
        # independent hand calculation with Decimal: win 2*(2-1)=2, loss -1, win 3*(0.5)=1.5, draw loses a home bet -1
        net = Decimal(2) + Decimal(-1) + Decimal("1.5") + Decimal(-1)
        o = tracker(s)["overall"]
        assert o["units_profit"] == float(net) and o["settled_units"] == 7.0 and o["roi"] == pytest.approx(float(net / 7), abs=1e-4)
        assert o["gross_profit_units"] == 3.5 and o["gross_loss_units"] == -2.0 and o["total_recorded_units"] == 7.0
        assert o["average_odds"] == pytest.approx(2.1) and o["longest_losing_streak"] == 1
        free = tracker(s, filters={"tier": "free"})["overall"]
        assert free["settled"] == 2 and free["units_profit"] == pytest.approx(1.0)
        recent = tracker(s, filters={"start": date.today() - timedelta(days=2), "end": date.today()})["overall"]
        assert recent["settled"] == 2
        assert tracker(s)["by_tier"]["vip"]["units_profit"] == pytest.approx(0.5)


def test_csv_export_is_scoped_by_tier_and_neutralises_formulas(env):
    with db() as s:
        publish(s, event(s, 2, 0, "completed"), tier="free", title="=HYPERLINK(\"http://x\")")
        publish(s, event(s, 2, 0, "completed"), tier="vip", title="vip play")
        s.commit()
    c = TestClient(env, base_url="http://testserver")
    r = c.get("/api/export.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "vip play" not in r.text and "'=HYPERLINK" in r.text and r.text.count("\n") == 2
    rep = c.get("/api/tracker?range=all&basis=settled&tier=free").json()
    assert rep["filters"]["tier"] == "free" and c.get("/api/tracker?range=nonsense").status_code == 422
