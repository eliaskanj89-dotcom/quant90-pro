"""Provider health monitoring: freshness against each source's expected refresh cadence,
last success, consecutive failures and open reconciliation issues."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from quant90.core.provenance import utcnow
from quant90.storage.db import IngestRun, ReconciliationLog, Source

# How old the last successful sync may be before a source is flagged. None = frozen dataset.
EXPECTED_MAX_AGE = {
    "nflverse": timedelta(days=2), "f1db": timedelta(days=10), "intl_results": timedelta(days=14),
    "retrosheet": timedelta(days=400), "fivethirtyeight_nba": None, "openfootball_ucl": timedelta(days=7),
    "statsbomb_open": timedelta(days=90), "football_data_uk": timedelta(days=7), "clubelo": timedelta(days=2),
    "openfootball_leagues": timedelta(days=2), "tennis_mcp": timedelta(days=14), "nflverse_team_stats": timedelta(days=3),
    "football_data_current": timedelta(days=5), "jolpica_f1": timedelta(days=3), "cricsheet": timedelta(days=3),
    "lichess_broadcasts": timedelta(days=40), "the_odds_api": timedelta(days=2),
}


def provider_status(session: Session) -> list[dict]:
    now = utcnow()
    out = []
    for src in session.execute(select(Source)).scalars():
        runs = session.execute(select(IngestRun).where(IngestRun.source_id == src.id)
                               .order_by(IngestRun.started_at.desc()).limit(20)).scalars().all()
        last_ok = next((r for r in runs if r.status == "ok"), None)
        fails = 0
        for r in runs:
            if r.status == "ok":
                break
            if r.status in ("failed", "blocked"):
                fails += 1
        max_age = EXPECTED_MAX_AGE.get(src.id, timedelta(days=30))
        if runs and runs[0].status == "not_configured" and last_ok is None:
            state = "not_configured"
        elif not runs:
            state = "never_synced" if src.terms_status != "not_configured" else "not_configured"
        elif last_ok is None:
            state = "failing"
        else:
            finished = last_ok.finished_at if last_ok.finished_at.tzinfo else last_ok.finished_at.replace(tzinfo=now.tzinfo)
            age = now - finished
            state = "frozen_dataset" if max_age is None else ("stale" if age > max_age else "fresh")
            if fails:
                state = f"{state}_with_recent_failures"
        out.append({"source": src.id, "name": src.name, "live_capable": src.live_capable, "live_active": False,
                    "state": state, "last_success": last_ok.finished_at.isoformat() if last_ok else None,
                    "consecutive_failures": fails, "last_error": (runs[0].detail or {}).get("error") if runs and runs[0].status != "ok" else None,
                    "expected_refresh": "frozen" if max_age is None else f"<= {max_age.days} days"})
    return out


def open_issues(session: Session, limit: int = 200) -> list[dict]:
    q = (select(ReconciliationLog).where(ReconciliationLog.resolved.is_(False))
         .order_by(ReconciliationLog.checked_at.desc()).limit(limit))
    return [{"checked_at": r.checked_at.isoformat(), "kind": r.kind, "entity": r.entity, "entity_id": r.entity_id,
             "detail": r.detail} for r in session.execute(q).scalars()]


def issue_counts(session: Session) -> dict:
    return dict(session.execute(select(ReconciliationLog.kind, func.count()).group_by(ReconciliationLog.kind)).all())
