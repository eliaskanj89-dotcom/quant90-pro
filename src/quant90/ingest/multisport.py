"""Idempotent multi-sport ingest with result reconciliation.

Events are keyed by (source_id, source_key). On every sync:
* new events are inserted;
* a changed status or score is applied AND written to reconciliation_log (old -> new), so a
  corrected or late result is auditable rather than silently overwritten;
* lines, results and forecasts are only ever added for keys that do not exist yet (first
  published value wins; a later different value is logged, not overwritten).
"""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from quant90.adapters.base import ProviderBlocked
from quant90.adapters.multisport import ALL_MULTISPORT
from quant90.core.provenance import utcnow
from quant90.storage.db import (Athlete, IngestRun, ReconciliationLog, Source, SportEvent, SportEventForecast, SportEventLine,
                                SportEventPeriod, SportEventPrice, SportEventResult, SportEventStat)

# Allowed event statuses. Anything else from a source is mapped to 'unknown' and logged, never guessed.
STATUSES = {"scheduled", "in_progress", "completed", "postponed", "cancelled", "abandoned", "suspended",
            "incomplete", "result_pending", "unknown"}
# A 'scheduled' event whose date is this many days in the past, with no result from the source, becomes
# 'result_pending': the game has (probably) been played but the source has not published the score yet.
PENDING_AFTER_DAYS = 1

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
    stale_day = now.date() - timedelta(days=PENDING_AFTER_DAYS)
    for ev in events:
        if ev.get("status") == "scheduled" and ev.get("event_date") and ev["event_date"] < stale_day:
            ev["status"] = "result_pending"
        if ev.get("status") not in STATUSES:
            ev["detail"] = {**(ev.get("detail") or {}), "source_status": ev.get("status")}
            ev["status"] = "unknown"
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
            diff = {k: [str(getattr(row, k)), str(ev.get(k))] for k in ("status", "home_score", "away_score", "event_date",
                                                                         "start_local") if getattr(row, k) != ev.get(k)}
            if diff:
                if row.status != ev.get("status"):
                    kind = "status_changed"
                elif set(diff) <= {"event_date", "start_local"}:
                    kind = "rescheduled"
                else:
                    kind = "result_changed"
                routine = row.status in ("scheduled", "in_progress", "result_pending") and \
                    ev.get("status") in ("in_progress", "completed", "result_pending") \
                    and "event_date" not in diff
                if not routine:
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
    periods, stats, prices = _children(session, sid, events, existing, now)
    athletes = _athletes(session, sid, events)
    for table, batch in ((SportEventLine, lines), (SportEventResult, results), (SportEventForecast, forecasts),
                         (SportEventPeriod, periods), (SportEventStat, stats), (SportEventPrice, prices),
                         (Athlete, athletes), (ReconciliationLog, logs)):
        for i in range(0, len(batch), 5000):
            session.execute(insert(table), batch[i:i + 5000])
    session.flush()
    return {"events_in": len(events), "new_events": new_ev, "changed_events": changed, "lines_added": len(lines),
            "results_added": len(results), "forecasts_added": len(forecasts), "periods_added": len(periods),
            "stats_added": len(stats), "prices_added": len(prices), "athletes_added": len(athletes),
            "reconciliation_entries": len(logs)}


def _children(session: Session, sid: str, events: list[dict], existing: dict, now) -> tuple[list, list, list]:
    """Period scores and stats: first published value wins (idempotent). Prices: append-only snapshots."""
    have_p = {(r.event_id, r.period) for r in session.execute(
        select(SportEventPeriod.event_id, SportEventPeriod.period).where(SportEventPeriod.source_id == sid))}
    have_s = {(r.event_id, r.entity_kind, r.entity, r.stat) for r in session.execute(
        select(SportEventStat.event_id, SportEventStat.entity_kind, SportEventStat.entity, SportEventStat.stat)
        .where(SportEventStat.source_id == sid))}
    want_prices = any(ev.get("prices") for ev in events)
    have_px = set()
    if want_prices:
        have_px = {(r.event_id, r.bookmaker, r.market, r.selection, r.line, r.captured_at.replace(tzinfo=None)) for r in
                   session.execute(select(SportEventPrice).where(SportEventPrice.source_id == sid)).scalars()}
    periods, stats, prices = [], [], []
    for ev in events:
        eid = existing[ev["source_key"]].id
        for i, p in enumerate(ev.get("periods", [])):
            if (eid, p["period"]) not in have_p:
                have_p.add((eid, p["period"]))
                periods.append(dict(event_id=eid, source_id=sid, seq=p.get("seq", i + 1), period=p["period"],
                                    home=p.get("home"), away=p.get("away")))
        for st in ev.get("stats", []):
            k = (eid, st["entity_kind"], st["entity"], st["stat"])
            if k not in have_s:
                have_s.add(k)
                stats.append(dict(event_id=eid, source_id=sid, **st))
        for px in ev.get("prices", []):
            cap = px.get("captured_at", now)
            k = (eid, px["bookmaker"], px["market"], px["selection"], px.get("line"), cap.replace(tzinfo=None))
            if k not in have_px:
                have_px.add(k)
                prices.append(dict(event_id=eid, source_id=sid, captured_at=cap, line=px.get("line"),
                                   bookmaker=px["bookmaker"], market=px["market"], selection=px["selection"],
                                   odds_decimal=px["odds_decimal"], bookmaker_updated_at=px.get("bookmaker_updated_at")))
    return periods, stats, prices


def _athletes(session: Session, sid: str, events: list[dict]) -> list[dict]:
    have = {r for r in session.execute(select(Athlete.source_key).where(Athlete.source_id == sid)).scalars()}
    out = []
    for ev in events:
        for a in ev.get("athletes", []):
            if a["source_key"] not in have:
                have.add(a["source_key"])
                out.append(dict(source_id=sid, sport=ev["sport"], name=a["name"], country=a.get("country"),
                                detail=a.get("detail"), source_key=a["source_key"]))
    return out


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
