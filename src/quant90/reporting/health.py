"""Source health: adapter reachability, last ingest run and data freshness per source.

Freshness for historical sources is the date of the latest record. Nothing here is live.
"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from quant90.adapters.football_data_uk import FootballDataUK
from quant90.adapters.future_providers import ALL_FUTURE
from quant90.adapters.openfootball_ucl import OpenFootballUCL
from quant90.adapters.statsbomb import StatsBombOpenData
from quant90.storage.db import Fixture, IngestRun, Lineup, Source


def adapters(root: Path) -> list:
    return [FootballDataUK(root / "raw" / "football_data_uk"),
            OpenFootballUCL(root / "raw" / "openfootball" / "champions-league"),
            StatsBombOpenData(root / "raw" / "statsbomb" / "open-data"), *ALL_FUTURE]


def source_health(session: Session | None, root: Path, check_network: bool = True) -> list[dict]:
    out = []
    for a in adapters(root):
        m = a.meta
        if check_network or m.id not in ("football_data_uk", "clubelo"):
            h = a.health()
            status, detail = h.status, h.detail
        else:
            status, detail = "not_checked", "network check skipped"
        row = {"source": m.id, "name": m.name, "kind": m.kind, "licence": m.licence, "terms_status": m.terms_status,
               "live_capable": m.live_capable, "live_active": False, "status": status, "detail": detail,
               "last_ingest": None, "last_ingest_status": None, "rows_written": None, "latest_record_date": None,
               "freshness": "missing"}
        if session is not None and session.get(Source, m.id) is not None:
            run = session.execute(select(IngestRun).where(IngestRun.source_id == m.id)
                                  .order_by(IngestRun.started_at.desc()).limit(1)).scalar()
            if run:
                row.update(last_ingest=run.finished_at.isoformat() if run.finished_at else None,
                           last_ingest_status=run.status, rows_written=run.rows_written)
            latest = session.execute(select(func.max(Fixture.match_date)).where(Fixture.result_source_id == m.id)).scalar()
            via_lineups = session.execute(select(func.max(Fixture.match_date)).join(Lineup, Lineup.fixture_id == Fixture.id)
                                          .where(Lineup.source_id == m.id)).scalar()
            latest = max([d for d in (latest, via_lineups) if d], default=None)
            if latest:
                row.update(latest_record_date=latest.isoformat(), freshness="historical")
        out.append(row)
    return out
