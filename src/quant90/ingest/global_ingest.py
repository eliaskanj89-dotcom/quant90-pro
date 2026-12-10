"""QUANT90 GLOBAL collector: one entry point that refreshes every source on its own cadence.

* Each source has `min_interval_minutes`; a source whose last successful run is newer than that is
  skipped (status 'skipped_recent'), so the collector can be triggered often without hammering a provider.
* Each source is isolated: a blocked or failing source is recorded in ingest_run and the others continue.
* Post-steps run after their source: ClubElo ratings -> team_rating; nflverse team stats -> sport_event_stat;
  openfootball league results are cross-checked against Football-Data fixtures (reconciliation_log).
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import and_, insert, select
from sqlalchemy.orm import Session

from quant90.adapters.base import ProviderBlocked, ProviderNotConfigured
from quant90.adapters.global_sources import (ClubEloRatings, FootballDataCurrent, GLOBAL_SOURCES, NFL_STATS,
                                             NFLverseTeamStats, TheOddsAPIFree, _season_start)
from quant90.adapters.multisport import ALL_MULTISPORT
from quant90.core.provenance import utcnow
from quant90.identity.resolve import Resolver, normalise
from quant90.ingest.multisport import ensure_source, ingest_events
from quant90.storage.db import (Fixture, IngestRun, ReconciliationLog, SportEvent, SportEventStat, Team, TeamRating)

COLLECTOR = [FootballDataCurrent, *ALL_MULTISPORT, *GLOBAL_SOURCES, NFLverseTeamStats, TheOddsAPIFree]
BY_ID = {c.meta.id: c for c in COLLECTOR}


def last_ok(session: Session, source_id: str):
    return session.execute(select(IngestRun.finished_at).where(IngestRun.source_id == source_id, IngestRun.status == "ok")
                           .order_by(IngestRun.finished_at.desc()).limit(1)).scalar()


def due(session: Session, cls, now=None) -> bool:
    t = last_ok(session, cls.meta.id)
    if t is None:
        return True
    now = now or utcnow()
    if t.tzinfo is None:
        t = t.replace(tzinfo=now.tzinfo)
    return now - t >= timedelta(minutes=cls.meta.min_interval_minutes)


# ------------------------------------------------------------------------------ post-steps
def ingest_clubelo_ratings(session: Session, ad: ClubEloRatings) -> dict:
    """Ratings for clubs that resolve to an existing team. Unmatched clubs are counted, never auto-created."""
    rows = ad.ratings()
    if not rows:
        return {"ratings": 0}
    res = Resolver(session)
    as_of = date.fromisoformat(sorted(n for n in ad.manifest() if n.startswith("ratings_"))[-1][8:18])
    have = {t for t in session.execute(select(TeamRating.team_id).where(TeamRating.model == "clubelo",
                                                                         TeamRating.as_of == as_of)).scalars()}
    batch, unmatched = [], 0
    for r in rows:
        tid = res.lookup("clubelo", r["club"])
        if tid is None or r["elo"] is None:
            unmatched += 1
            continue
        if tid not in have:
            have.add(tid)
            batch.append(dict(team_id=tid, model="clubelo", as_of=as_of, rating=r["elo"], source_id="clubelo"))
    if batch:
        session.execute(insert(TeamRating), batch)
    return {"ratings": len(batch), "clubs_not_in_db": unmatched, "as_of": as_of.isoformat()}


def attach_nfl_team_stats(session: Session, ad: NFLverseTeamStats) -> dict:
    ev = {k: i for k, i in session.execute(select(SportEvent.source_key, SportEvent.id)
                                           .where(SportEvent.source_id == "nflverse"))}
    home = {i: h for i, h in session.execute(select(SportEvent.id, SportEvent.home).where(SportEvent.source_id == "nflverse"))}
    have = {(e, t, s) for e, t, s in session.execute(select(SportEventStat.event_id, SportEventStat.entity, SportEventStat.stat)
                                                     .where(SportEventStat.source_id == ad.meta.id))}
    batch, orphan = [], 0
    for r in ad.team_rows():
        eid = ev.get(r.get("game_id"))
        if eid is None:
            orphan += 1
            continue
        side = "home" if home.get(eid) == r["team"] else "away"
        for k in NFL_STATS:
            if (eid, r["team"], k) in have or k not in r:
                continue
            have.add((eid, r["team"], k))
            v = r[k]
            batch.append(dict(event_id=eid, entity_kind="team", entity=r["team"], side=side, stat=k,
                              value=None if v in ("", "NA") else float(v), source_id=ad.meta.id))
    for i in range(0, len(batch), 5000):
        session.execute(insert(SportEventStat), batch[i:i + 5000])
    return {"stats_added": len(batch), "rows_without_schedule_game": orphan}


def reconcile_openfootball(session: Session) -> dict:
    """Cross-check completed openfootball league results against Football-Data fixtures (same date, teams)."""
    res = Resolver(session)
    events = session.execute(select(SportEvent).where(SportEvent.source_id == "openfootball_leagues",
                                                      SportEvent.status.in_(["completed", "result_pending"]))).scalars().all()
    logged = {e for e in session.execute(select(ReconciliationLog.entity_id)
                                         .where(ReconciliationLog.kind == "cross_source_mismatch")).scalars()}
    matched = unresolved_teams = no_fixture = mismatches = pending_filled = 0
    unknown, outside = set(), set()
    for e in events:
        h, a = res.lookup("openfootball", e.home), res.lookup("openfootball", e.away)
        if h is None or a is None:
            missing = [n for n, t in ((e.home, h), (e.away, a)) if t is None]
            if all(normalise(n) in res.aliases for n in missing):
                outside.update(missing)  # reviewed alias, club has no Football-Data top-flight season in the DB
            else:
                unresolved_teams += 1
                unknown.update(missing)
            continue
        fx = session.execute(select(Fixture).where(and_(Fixture.home_team_id == h, Fixture.away_team_id == a,
                                                        Fixture.match_date.between(e.event_date - timedelta(days=1),
                                                                                   e.event_date + timedelta(days=1))))).scalar()
        if fx is None:
            no_fixture += 1
            continue
        if e.status == "result_pending":
            # keep sources separate: openfootball's own status stays, the other source's result is referenced
            if fx.fthg is not None and (e.detail or {}).get("football_data_uk_result") != [fx.fthg, fx.ftag]:
                e.detail = {**(e.detail or {}), "football_data_uk_result": [fx.fthg, fx.ftag], "fixture_id": fx.id}
                pending_filled += 1
            continue
        matched += 1
        if (fx.fthg, fx.ftag) != (int(e.home_score), int(e.away_score)) and e.id not in logged:
            mismatches += 1
            session.add(ReconciliationLog(checked_at=utcnow(), kind="cross_source_mismatch", entity="sport_event",
                                          entity_id=e.id, resolved=False,
                                          detail={"openfootball": [e.home_score, e.away_score],
                                                  "football_data_uk": [fx.fthg, fx.ftag], "fixture_id": fx.id}))
    return {"events_checked": len(events), "matched_to_fixture": matched, "no_fixture_yet": no_fixture,
            "unresolved_team_names": sorted(unknown)[:50], "events_with_unresolved_team": unresolved_teams,
            "clubs_outside_football_data_db": sorted(outside),
            "new_score_mismatches": mismatches, "pending_here_but_final_in_football_data": pending_filled}


def football_data_current(session: Session, root: Path) -> dict:
    """Download the current and previous season for the five leagues, then run the football ingest (idempotent)."""
    from quant90.adapters.football_data_uk import DIVISIONS, FootballDataUK, season_code
    from quant90.ingest.pipeline import Ingestor
    fd = FootballDataUK(root / "raw" / "football_data_uk")
    y = _season_start()
    got, failed = [], []
    for div in DIVISIONS:
        for start in (y - 1, y):
            try:
                fd.download(div, season_code(start))
                got.append(f"{div}_{season_code(start)}")
            except ProviderBlocked as exc:
                failed.append(str(exc)[:200])
    if not got:
        raise ProviderBlocked("; ".join(failed[:2]) or "no files")
    ing = Ingestor(session, root)
    ing.seed()
    run = ing.football_data()
    return {"files": got, "download_errors": failed, "fixtures_written": run.rows_written,
            "football_ingest_status": run.status}


# ------------------------------------------------------------------------------ collector
def collect_one(session: Session, cls, root: Path, download: bool = True, force: bool = False) -> dict:
    sid = cls.meta.id
    if not force and not due(session, cls):
        return {"source": sid, "status": "skipped_recent", "min_interval_minutes": cls.meta.min_interval_minutes}
    ad = cls(root)
    ensure_source(session, ad)
    session.commit()  # the source row must survive a rollback of a failed run
    run = IngestRun(source_id=sid, started_at=utcnow(), status="running", detail={})
    session.add(run)
    session.flush()
    detail: dict = {}
    try:
        if cls is FootballDataCurrent:
            detail.update(football_data_current(session, root) if download else {"note": "download disabled"})
        else:
            if download:
                detail["download"] = ad.sync()
            if not ad.manifest():
                raise ProviderBlocked("no local files; download has not succeeded yet")
            detail.update(ingest_events(session, ad, ad.events()))
            if cls is ClubEloRatings:
                detail["ratings"] = ingest_clubelo_ratings(session, ad)
            elif cls is NFLverseTeamStats:
                detail.update(attach_nfl_team_stats(session, ad))
            elif sid == "openfootball_leagues":
                detail["reconciliation"] = reconcile_openfootball(session)
            if cls is TheOddsAPIFree:
                detail["quota"] = ad.last_quota
        run.status = "ok"
    except ProviderNotConfigured as exc:
        run.status, detail["error"] = "not_configured", str(exc)
    except ProviderBlocked as exc:
        run.status, detail["error"] = "blocked", str(exc)[:500]
    except Exception as exc:  # noqa: BLE001  previous data stays untouched
        session.rollback()
        session.add(run)
        run.status, detail["error"] = "failed", f"{type(exc).__name__}: {str(exc)[:400]}"
    run.rows_in = detail.get("events_in", 0)
    run.rows_written = detail.get("new_events", detail.get("fixtures_written", 0))
    run.detail, run.finished_at = detail, utcnow()
    session.commit()
    return {"source": sid, "status": run.status, **detail}


def collect(session: Session, root: Path, sources: list[str] | None = None, download: bool = True,
            force: bool = False) -> list[dict]:
    order = [c for c in COLLECTOR if not sources or c.meta.id in sources]
    # schedules before the stats that attach to them
    order.sort(key=lambda c: c is NFLverseTeamStats)
    return [collect_one(session, c, root, download, force) for c in order]


def source_catalogue() -> list[dict]:
    """Static facts per source for the coverage matrix and the automation page."""
    return [{"source": c.meta.id, "name": c.meta.name, "licence": c.meta.licence, "latency": c.meta.latency,
             "min_interval_minutes": c.meta.min_interval_minutes, "cost": c.meta.cost, "url": c.meta.url,
             "notes": c.meta.notes} for c in COLLECTOR]


def team_count(session: Session) -> int:
    return session.query(Team).count()
