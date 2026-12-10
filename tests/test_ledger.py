from datetime import date, datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from quant90.core import ledger
from quant90.storage.db import Competition, Fixture, Season, Source, Team


def _fixture(s):
    s.add(Source(id="t", name="t", kind="dataset", licence="x", terms_status="approved", url=None, live_capable=False))
    s.add(Competition(id="E0", code="E0", name="EPL", country="England", kind="league"))
    s.add_all([Team(id="h", name="H"), Team(id="a", name="A"), Season(id="s", competition_id="E0", label="2020/21")])
    s.flush()
    s.add(Fixture(id="f", competition_id="E0", season_id="s", match_date=date(2020, 9, 12), home_team_id="h",
                  away_team_id="a", result_source_id="t"))
    s.flush()


def _recs(n):
    t = datetime(2020, 9, 11, tzinfo=timezone.utc)
    return [dict(fixture_id="f", run_id="r", model_id="m", model_version="1", family="independent", market_key="FT:1X2",
                 selection=sel, probability=p, as_of=t, mode="backtest_replay")
            for sel, p in zip("HDA"[:n], (0.5, 0.3, 0.2))]


def test_chain_verifies(session):
    _fixture(session)
    ledger.append(session, _recs(3))
    session.commit()
    ok, n, bad = ledger.verify_chain(session)
    assert ok and n == 3 and bad is None


def test_update_and_delete_blocked(session):
    _fixture(session)
    ledger.append(session, _recs(3))
    session.commit()
    with pytest.raises(DatabaseError):
        session.execute(text("UPDATE prediction SET probability=0.9 WHERE seq=1"))
    session.rollback()
    with pytest.raises(DatabaseError):
        session.execute(text("DELETE FROM prediction"))
    session.rollback()


def test_tampering_detected(session):
    _fixture(session)
    ledger.append(session, _recs(3))
    session.commit()
    session.execute(text("DROP TRIGGER prediction_no_update"))  # simulate an attacker with DDL rights
    session.execute(text("UPDATE prediction SET probability=0.9 WHERE seq=2"))
    session.commit()
    ok, n, bad = ledger.verify_chain(session)
    assert not ok and bad == "2"


def test_rejects_invalid_probability(session):
    _fixture(session)
    r = _recs(1)
    r[0]["probability"] = 1.2
    with pytest.raises(ValueError):
        ledger.append(session, r)
