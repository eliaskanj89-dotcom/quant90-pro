from datetime import date, datetime, timezone

import pytest
from pydantic import ValidationError

from quant90.adapters.splits import SplitRecord, store_splits
from quant90.storage.db import Competition, Fixture, Season, Source, SplitsCoverage, Team

T0 = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)


def rec(**kw):
    base = dict(fixture_id="f", provider="sportradar_splits", originating_bookmakers="BookA", market_key="FT:1X2",
                selection="H", ticket_pct=50.0, money_pct=40.0, captured_at=T0, source_id="sportradar_splits")
    return SplitRecord(**(base | kw))


def test_validation_rejects_bad_values():
    with pytest.raises(ValidationError):
        rec(ticket_pct=120.0)
    with pytest.raises(ValidationError):
        rec(captured_at=datetime(2026, 1, 1))
    with pytest.raises(ValidationError):
        rec(ticket_pct=None, money_pct=None)
    with pytest.raises(ValidationError):
        rec(market_key="BAD")


def _db(s):
    s.add(Source(id="sportradar_splits", name="x", kind="api", licence="x", terms_status="not_configured", url=None,
                 live_capable=True))
    s.add(Competition(id="E0", code="E0", name="EPL", country="England", kind="league"))
    s.add_all([Team(id="h", name="H"), Team(id="a", name="A"), Season(id="s", competition_id="E0", label="2025/26")])
    s.flush()
    s.add(Fixture(id="f", competition_id="E0", season_id="s", match_date=date(2026, 1, 2), home_team_id="h", away_team_id="a",
                  result_source_id="sportradar_splits"))
    s.add(SplitsCoverage(provider="sportradar_splits", competition_id="E0", season_label="2025/26", status="missing",
                         note="none", checked_at=T0))
    s.flush()


def test_store_updates_coverage_and_checks_sums(session):
    _db(session)
    ok = [rec(selection="H", ticket_pct=50, money_pct=40), rec(selection="D", ticket_pct=20, money_pct=25),
          rec(selection="A", ticket_pct=30, money_pct=35)]
    assert store_splits(session, ok) == 3
    assert session.query(SplitsCoverage).one().status == "partial"
    bad = [rec(selection="H", ticket_pct=80), rec(selection="D", ticket_pct=80)]
    with pytest.raises(ValueError):
        store_splits(session, bad)
