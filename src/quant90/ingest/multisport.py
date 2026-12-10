"""Idempotent multi-sport ingest with result reconciliation.

Events are keyed by (source_id, source_key). On every sync:
* new events are inserted;
* a changed status or score is applied AND written to reconciliation_log (old -> new), so a
  corrected or late result is auditable rather than silently overwritten;
* lines, results and forecasts are only ever added for keys that do not exist yet (first
  published value wins; a later different value is logged, not overwritten).
"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from quant90.adapters.base import ProviderBlocked
from quant90.adapters.multisport import ALL_MULTISPORT
from quant90.core.provenance import utcnow
from quant90.storage.db import (IngestRun, ReconciliationLog, Source, SportEvent, SportEventForecast, SportEventLine,
                                SportEventResult)

EVENT_FIELDS = ("sport", "competition", "season", "stage", "event_date", "start_local", "start_tz", "name", "home", "away",
                "home_score", "away_score", "status", "neutral", "detail")


def ensure_source(session: Session, adapter) -> None:
    m = adapter.meta
    if session.get(Source, m.id) is None:
        session.add(Source(id=m.id, name=m.name, kind=m.kind, licence=m.licence, terms_status=m.terms_status, url=m.url,
                           live_capable=m.live_capable, notes=m.notes))
        session.flush()


def ingest_events(session: Session, adapter, events: list[dict]) -> dict:
    sid = adapter.meta.id
    now = utcnow()
    existing = {e.source_key: e for e in session.execute(select(SportEvent).where(SportEvent.source_id == sid)).scalars()}
    have_lines = {(r.event_id, r.market, r.selection, r.phase): r for r in
                  session.execute(select(SportEventLine).where(SportEventLine.source_id == sid)).scalars()}
    have_res = {(r.event_id, r.competitor) for r in session.execute(
        select(SportEventResult.event_id, SportEventResult.competitor).where(SportEventResult.source_id == sid))}
    have_fc = {(r.event_id, r.model) for r in session.execute(
        select(SportEventForecast.event_id, SportEventForecast.model).where(SportEventForecast.source_id == sid))}
    new_ev = changed = 0
    lines, results, forecasts, logs = [], [], [], []
    seen = set()
    for ev in events:
        key = ev["source_key"]
        if key in seen:
            continue  # duplicate key inside one file: keep the first, never merge
        seen.add(key)
        row = existing.get(key)
        if row is None:
            row = SportEvent(source_id=sid, source_key=key, retrieved_at=now, updated_at=now,
                             **{k: ev.get(k) for k in EVENT_FIELDS})
            session.add(row)
            existing[key] = row
            new_ev += 1
        else:
            diff = {k: [str(getattr(row, k)), str(ev.get(k))] for k in ("status", "home_score", "away_score")
                    if getattr(row, k) != ev.get(k)}
            if diff:
                kind = "status_changed" if set(diff) == {"status"} or row.status != ev.get("status") else "result_changed"
                if not (row.status == "scheduled" and ev.get("status") == "completed"):
                    logs.append(dict(checked_at=now, kind=kind, entity="sport_event", entity_id=row.id, detail={"source": sid,
                                     "key": key, "changes": diff}, resolved=True))
                for k in EVENT_FIELDS:
                    setattr(row, k, ev.get(k))
                row.updated_at = now
                changed += 1
            row.retrieved_at = now
    session.flush()
    for ev in events:
        eid = existing[ev["source_key"]].id
        for ln in ev.get("lines", []):
            k = (eid, ln["market"], ln["selection"], ln["phase"])
            if k in have_lines:
                old = have_lines[k]
                if (old.line, old.odds_american) != (ln["line"], ln["odds_american"]):
                    logs.append(dict(checked_at=now, kind="line_changed_not_applied", entity="sport_event", entity_id=eid,
                                     detail={"source": sid, "market": ln["market"], "selection": ln["selection"],
                                             "stored": [old.line, old.odds_american], "new": [ln["line"], ln["odds_american"]]},
                                     resolved=False))
                continue
            have_lines[k] = SportEventLine(line=ln["line"], odds_american=ln["odds_american"])
            lines.append(dict(event_id=eid, source_id=sid, **ln))
        for r in ev.get("results", []):
            if (eid, r["competitor"]) not in have_res:
                have_res.add((eid, r["competitor"]))
                results.append(dict(event_id=eid, source_id=sid, **r))
        fc = ev.get("forecast")
        if fc and fc.get("prob_home") is not None and (eid, fc["model"]) not in have_fc:
            have_fc.add((eid, fc["model"]))
            forecasts.append(dict(event_id=eid, source_id=sid, **fc))
    for table, batch in ((SportEventLine, lines), (SportEventResult, results), (SportEventForecast, forecasts),
                         (ReconciliationLog, logs)):
        for i in range(0, len(batch), 5000):
            session.execute(insert(table), batch[i:i + 5000])
    session.flush()
    return {"events_in": len(events), "new_events": new_ev, "changed_events": changed, "lines_added": len(lines),
            "results_added": len(results), "forecasts_added": len(forecasts), "reconciliation_entries": len(logs)}


def sync_source(session: Session, adapter_cls, root: Path, download: bool = True) -> dict:
    adapter = adapter_cls(root)
    ensure_source(session, adapter)
    run = IngestRun(source_id=adapter.meta.id, started_at=utcnow(), status="running", detail={})
    session.add(run)
    session.flush()
    detail: dict = {}
    try:
        if download:
            detail["download"] = adapter.sync()
        if not adapter.manifest():
            raise ProviderBlocked("no local files; download has not succeeded yet")
        detail.update(ingest_events(session, adapter, adapter.events()))
        run.status = "ok"
    except ProviderBlocked as exc:
        run.status, detail["error"] = "blocked", str(exc)
    except Exception as exc:  # noqa: BLE001  parse errors are recorded, the previous data stays untouched
        session.rollback()
        session.add(run)
        run.status, detail["error"] = "failed", f"{type(exc).__name__}: {exc}"
    run.rows_in = detail.get("events_in", 0)
    run.rows_written = detail.get("new_events", 0)
    run.detail, run.finished_at = detail, utcnow()
    session.commit()
    return {"source": adapter.meta.id, "status": run.status, **detail}


def sync_all(session: Session, root: Path, sources: list[str] | None = None, download: bool = True) -> list[dict]:
    out = []
    for cls in ALL_MULTISPORT:
        if sources and cls.meta.id not in sources:
            continue
        out.append(sync_source(session, cls, root, download))
    return out
