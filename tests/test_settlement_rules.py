"""Automatic settlement: every outcome state, partial parlays, postponements and the manual-review rule."""
from datetime import date, timedelta

import pytest

pytest.importorskip("fastapi")
from quant90.api import deps, security  # noqa: E402
from quant90.services import publishing as P  # noqa: E402

from support_site import db, event, publish  # noqa: E402


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("QUANT90_DB_URL", f"sqlite:///{tmp_path}/s.sqlite")
    monkeypatch.setenv("QUANT90_JWT_SECRET", "x" * 40)
    deps.reset_factory()
    security.limiter.reset()
    from quant90.api.app import create_app
    create_app()


def outcome(s, pick):
    P.settle_due(s)
    st = P.current_settlement(s, pick.id)
    return (st.outcome, st.profit_units) if st else (P.pick_status(s, pick)["status"], None)


def test_win_loss_and_pending():
    with db() as s:
        assert outcome(s, publish(s, event(s, 2, 1, "completed"), odds=2.5)) == ("win", pytest.approx(1.5))
        assert outcome(s, publish(s, event(s, 0, 1, "completed"), odds=2.5)) == ("loss", -1.0)
        assert outcome(s, publish(s, event(s)))[0] == "pending"


def test_void_for_cancelled_and_postponed_stays_unsettled():
    with db() as s:
        assert outcome(s, publish(s, event(s, status="cancelled")))[0] == "void"
        pp = publish(s, event(s, status="postponed"))
        assert outcome(s, pp)[0] == "postponed" and P.current_settlement(s, pp.id) is None


def test_push_on_whole_line_and_half_results_on_quarter_lines():
    with db() as s:
        e = event(s, 2, 0, "completed")  # total goals 2
        assert outcome(s, publish(s, e, market="total", selection="over", line=2.0, odds=2.0))[0] == "push"
        assert outcome(s, publish(s, e, market="total", selection="over", line=1.75, odds=2.0)) == ("half_win", pytest.approx(0.5))
        assert outcome(s, publish(s, e, market="total", selection="over", line=2.25, odds=2.0)) == ("half_loss", -0.5)
        h = event(s, 1, 1, "completed")
        assert outcome(s, publish(s, h, market="spread", selection="home", line=-0.25, odds=2.0)) == ("half_loss", -0.5)
        assert outcome(s, publish(s, h, market="spread", selection="home", line=0.25, odds=2.0)) == ("half_win", pytest.approx(0.5))


def test_two_way_sport_tie_is_a_push_but_football_draw_loses_a_home_bet():
    with db() as s:
        nfl = event(s, 20, 20, "completed", sport="american_football", comp="NFL")
        assert outcome(s, publish(s, nfl, sport="american_football"))[0] == "push"
        assert outcome(s, publish(s, event(s, 1, 1, "completed")))[0] == "loss"


def test_parlay_partial_early_loss_and_full_settlement():
    with db() as s:
        a, b, c = event(s, 2, 0, "completed"), event(s), event(s, 0, 2, "completed")

        def legs(*evs):
            return [{"event_id": e.id, "event_name": "x", "market": "h2h", "selection": "home", "odds": 2.0} for e in evs]
        part = publish(s, None, kind="parlay", legs=legs(a, b), odds=4.0)
        assert outcome(s, part)[0] == "partial"
        assert P.pick_status(s, part)["legs_final"] == 1
        early = publish(s, None, kind="parlay", legs=legs(c, b), odds=4.0)
        assert outcome(s, early) == ("loss", -1.0)  # a lost leg settles the parlay although another leg is unplayed
        a2 = event(s, 3, 1, "completed")
        full = publish(s, None, kind="parlay", legs=legs(a, a2), odds=4.0)
        assert outcome(s, full) == ("win", pytest.approx(3.0))


def test_parlay_void_leg_drops_out():
    with db() as s:
        a, v = event(s, 2, 0, "completed"), event(s, status="cancelled")
        legs = [{"event_id": a.id, "event_name": "x", "market": "h2h", "selection": "home", "odds": 2.0},
                {"event_id": v.id, "event_name": "y", "market": "h2h", "selection": "home", "odds": 3.0}]
        assert outcome(s, publish(s, None, kind="parlay", legs=legs, odds=6.0)) == ("win", pytest.approx(1.0))


def test_unreliable_data_goes_to_manual_review_not_a_guess():
    with db() as s:
        no_score = publish(s, event(s, None, None, "completed"))
        stale = publish(s, event(s, day=date.today() - timedelta(days=9)))
        for p in (no_score, stale):
            assert outcome(s, p)[0] == "review" and P.current_settlement(s, p.id) is None
        assert {q["pick_id"] for q in P.review_queue(s)} == {no_score.id, stale.id}


def test_unsupported_market_or_unlinked_event_is_flagged():
    with db() as s:
        e = event(s, 1, 0, "completed")
        assert P._event_result(s, e.id, "btts", "yes", None)[0] == "review"
        assert P._event_result(s, None, "h2h", "home", None)[0] == "review"
        assert P._event_result(s, e.id, "total", "over", None)[0] == "review"


def test_manual_correction_requires_reason_and_keeps_history():
    with db() as s:
        p = publish(s, event(s, None, None, "completed"))
        P.settle_due(s)
        adm = P.AppUser if False else s.query(P.AppUser).first()
        with pytest.raises(P.PublishError):
            P.correct_settlement(s, p.id, adm, "win", " ")
        st = P.correct_settlement(s, p.id, adm, "win", "score confirmed from league site")
        assert st.settled_by == adm.id and st.supersedes_id is None
        st2 = P.correct_settlement(s, p.id, adm, "loss", "typo, it was a loss")
        assert st2.supersedes_id == st.id and P.current_settlement(s, p.id).outcome == "loss"
