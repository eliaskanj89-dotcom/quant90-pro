"""The experiment runner on SYNTHETIC test data (labelled; never real results). Proves the rules, not any finding about football."""
from datetime import date, timedelta

import numpy as np
import pytest
from sqlalchemy import update
from sqlalchemy.exc import DBAPIError

from quant90.api import deps
from quant90.research import experiments as EX
from quant90.storage.commercial import ExperimentRun
from quant90.storage.db import Bookmaker, Competition, Fixture, PriceObservation, Season, Source, Team
from support_site import db


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("QUANT90_DB_URL", f"sqlite:///{tmp_path}/x.sqlite")
    monkeypatch.setenv("QUANT90_JWT_SECRET", "x" * 40)
    deps.reset_factory()
    yield
    deps.reset_factory()


def build(s, n, draw_odds, draw_rate, seed=1):
    """n synthetic completed matches (is_demo) with Pinnacle closing 1X2: draw price fixed, draws happen at draw_rate."""
    rng = np.random.default_rng(seed)
    s.add_all([Source(id="synthetic", name="synthetic test data", kind="dataset", licence="test", terms_status="approved"),
               Competition(id="c", code="T0", name="Synthetic League", country="XX", kind="league"), Bookmaker(id="pinnacle", name="Pinnacle")])
    s.flush()
    s.add_all([Season(id="s", competition_id="c", label="2020/21"), Team(id="t1", name="A"), Team(id="t2", name="B")])
    s.flush()
    day0 = date(1998, 1, 1)
    for i in range(n):
        d = day0 + timedelta(days=i)
        res = "D" if rng.random() < draw_rate else ("H" if rng.random() < .5 else "A")
        f = Fixture(competition_id="c", season_id="s", match_date=d, home_team_id="t1", away_team_id="t2", status="completed",
                    fthg=1 if res in "DH" else 0, ftag=1 if res in "DA" else 2 if res == "A" else 0, result_source_id="synthetic", is_demo=True, stage=str(i))
        if res == "H":
            f.fthg, f.ftag = 2, 0
        s.add(f)
        s.flush()
        for sel, o in (("H", 2.6), ("D", draw_odds), ("A", 2.6)):
            s.add(PriceObservation(fixture_id=f.id, bookmaker_id="pinnacle", market_key="FT:1X2", selection=sel, odds_decimal=o, odds_raw=str(o),
                                   phase="closing", source_id="synthetic"))
    s.commit()


def test_fair_market_is_not_supported_and_result_is_recorded():
    s = db()
    build(s, 9000, 3.4, 1 / 3.4)           # draws priced exactly fairly: no edge exists
    out = EX.run_due(s, only=["BS-012-draw-bands"], force=True)
    s.commit()
    r = s.query(ExperimentRun).one()
    assert out[0]["verdict"] == "NOT_SUPPORTED" and r.status == "completed" and r.data_fingerprint and r.n_rows == 9000
    band = next(b for b in r.result["bands"] if b["band"] == "3.00-3.75")
    assert band["holdout"]["roi_ci95"][0] < 0 < band["holdout"]["roi_ci95"][1] or band["holdout"]["roi_ci95"][1] <= 0.1


def test_planted_edge_is_detected_by_the_pre_stated_rule():
    s = db()
    build(s, 9000, 3.4, 0.40)              # draws happen far more often than the price implies
    EX.run_due(s, only=["BS-012-draw-bands"], force=True)
    s.commit()
    assert s.query(ExperimentRun).one().verdict == "SUPPORTED"


def test_insufficient_data_is_recorded_not_run_and_runs_are_append_only():
    s = db()
    build(s, 200, 3.4, 0.3)
    EX.run_due(s, force=True)
    s.commit()
    runs = s.query(ExperimentRun).all()
    assert {r.status for r in runs} == {"insufficient_data"} and all(r.result is None for r in runs)
    with pytest.raises(DBAPIError):
        s.execute(update(ExperimentRun).values(verdict="SUPPORTED"))
    s.rollback()
    assert EX.run_due(s)[0].get("skipped") == "not due"     # cadence respected
    summ = EX.summary(s)
    assert summ["registered"] == 2 and len(summ["completed"]) == 2


def test_repeat_run_same_data_same_result():
    s = db()
    build(s, 9000, 3.4, 0.30)
    EX.run_due(s, only=["BS-012-draw-bands"], force=True)
    EX.run_due(s, only=["BS-012-draw-bands"], force=True)
    s.commit()
    a, b = s.query(ExperimentRun).order_by(ExperimentRun.finished_at).all()
    assert a.data_fingerprint == b.data_fingerprint and a.result == b.result   # reproducible (seeded bootstrap)
