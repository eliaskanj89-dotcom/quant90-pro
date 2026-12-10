"""Research publication workflow, settlement and the permanent record.

Rules enforced here (not in the UI):
* Nothing reaches members without an admin approval; scheduling only applies to approved entries.
* Publication copies the entry into an append-only, hash-chained record (published_pick).
* Settlement is automatic from stored final scores where the market is supported; a correction is a new
  settlement row that supersedes the old one, with a required reason and an audit entry.
* Compliance checks block entries that promise outcomes, lack an observed price with source and time, or
  show a model estimate without an uncertainty interval.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from quant90.core.settlement import Result, profit, settle_1x2, settle_asian_handicap, settle_total
from quant90.storage.commercial import (AuditLog, AppUser, NotificationOutbox, PickSettlement, PublishedPick,
                                        ResearchEntry)
from quant90.storage.db import SportEvent, SportEventLine

# Phrases that promise or imply certain outcomes. Blocked at approval and publication.
BANNED = re.compile(r"\b(guarantee[sd]?|guaranteed|sure\s*(win|thing|bet)|risk[- ]?free|can'?t lose|cannot lose|"
                    r"lock(ed)?\s*(of the day|pick)?|free money|100\s*%\s*(win|certain)|fixed match)\b", re.I)
MARKETS = {"h2h", "total", "spread", "parlay"}
EDITABLE = {"draft", "in_review", "rejected"}


def now() -> datetime:
    return datetime.now(timezone.utc)


def audit(session: Session, actor_id: str | None, action: str, entity: str, entity_id: str | None, detail=None,
          ip: str | None = None) -> None:
    session.add(AuditLog(at=now(), actor_id=actor_id, action=action, entity=entity, entity_id=entity_id, detail=detail,
                         ip=ip))


class PublishError(ValueError):
    pass


# ------------------------------------------------------------------------------ validation
def compliance_problems(e: ResearchEntry) -> list[str]:
    p: list[str] = []
    text = " ".join(filter(None, [e.title, e.rationale, e.validation_note]))
    if m := BANNED.search(text):
        p.append(f"wording promises or implies a certain outcome: '{m.group(0)}'")
    if not (e.rationale or "").strip():
        p.append("a research rationale is required")
    if not e.sources:
        p.append("at least one data source must be listed")
    if e.kind in ("pick", "parlay"):
        if e.market not in MARKETS:
            p.append("market must be one of h2h, total, spread, parlay")
        if not e.observed_odds or e.observed_odds <= 1.0:
            p.append("observed decimal odds (> 1.0) are required")
        if not e.odds_source or e.odds_captured_at is None:
            p.append("odds source and capture time are required (observed prices are facts, not estimates)")
        if e.model_prob is not None and (e.prob_low is None or e.prob_high is None):
            p.append("a model probability needs an uncertainty interval (prob_low, prob_high)")
        if e.model_prob is not None and not (0 < e.model_prob < 1):
            p.append("model probability must be between 0 and 1")
        if e.prob_low is not None and e.prob_high is not None and not (e.prob_low <= (e.model_prob or e.prob_low) <= e.prob_high):
            p.append("model probability must sit inside its interval")
    if e.kind == "pick" and e.market in ("total", "spread") and e.line is None:
        p.append("a line is required for totals and spreads")
    if e.kind == "pick" and e.market in ("h2h", "total", "spread") and not e.event_id:
        p.append("a linked event is required so the pick can be settled automatically")
    if e.kind == "parlay":
        legs = e.legs or []
        if len(legs) < 2:
            p.append("a parlay needs at least two legs")
        for i, leg in enumerate(legs, 1):
            for k in ("event_id", "market", "selection", "odds"):
                if leg.get(k) in (None, ""):
                    p.append(f"leg {i}: {k} is required")
        if len({l.get("event_id") for l in legs}) < len(legs):
            p.append("legs on the same event are correlated; publish them as one entry per event, not as a parlay")
    if not e.is_demo and e.model_prob is not None and not (e.validation_note or "").strip():
        p.append("a validation note is required when a model estimate is shown (what out-of-sample evidence exists)")
    return p


def combined_odds(legs: list[dict]) -> float:
    o = 1.0
    for leg in legs:
        o *= float(leg["odds"])
    return round(o, 4)


# ------------------------------------------------------------------------------ workflow
def _get(session: Session, entry_id: str) -> ResearchEntry:
    e = session.get(ResearchEntry, entry_id)
    if e is None:
        raise PublishError("entry not found")
    return e


def submit_for_review(session: Session, entry_id: str, actor: AppUser) -> ResearchEntry:
    e = _get(session, entry_id)
    if e.status not in ("draft", "rejected"):
        raise PublishError(f"cannot submit an entry in status {e.status}")
    e.status, e.updated_at = "in_review", now()
    audit(session, actor.id, "entry.submit", "research_entry", e.id)
    return e


def approve(session: Session, entry_id: str, actor: AppUser) -> ResearchEntry:
    e = _get(session, entry_id)
    if actor.role != "admin":
        raise PublishError("only an administrator can approve")
    if e.status not in ("in_review", "draft"):
        raise PublishError(f"cannot approve an entry in status {e.status}")
    if problems := compliance_problems(e):
        raise PublishError("; ".join(problems))
    e.status, e.approved_by, e.approved_at, e.updated_at = "approved", actor.id, now(), now()
    audit(session, actor.id, "entry.approve", "research_entry", e.id, {"tier": e.tier})
    return e


def reject(session: Session, entry_id: str, actor: AppUser, reason: str) -> ResearchEntry:
    e = _get(session, entry_id)
    if e.status == "published":
        raise PublishError("a published entry cannot be rejected; publish a correction instead")
    e.status, e.updated_at = "rejected", now()
    e.validation_note = ((e.validation_note or "") + f"\n[rejected] {reason}").strip()
    audit(session, actor.id, "entry.reject", "research_entry", e.id, {"reason": reason})
    return e


def schedule(session: Session, entry_id: str, actor: AppUser, when: datetime) -> ResearchEntry:
    e = _get(session, entry_id)
    if e.status not in ("approved", "scheduled"):
        raise PublishError("only an approved entry can be scheduled")
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    e.status, e.scheduled_for, e.updated_at = "scheduled", when, now()
    audit(session, actor.id, "entry.schedule", "research_entry", e.id, {"for": when.isoformat()})
    return e


def update_entry(session: Session, entry_id: str, actor: AppUser, fields: dict) -> ResearchEntry:
    e = _get(session, entry_id)
    if e.status not in EDITABLE:
        raise PublishError(f"an entry in status {e.status} cannot be edited; reject it back to draft first")
    for k, v in fields.items():
        setattr(e, k, v)
    e.updated_at = now()
    audit(session, actor.id, "entry.update", "research_entry", e.id, {"fields": sorted(fields)})
    return e


def _hash(prev: str, seq: int, entry_id: str, snapshot: dict, published_at: datetime) -> str:
    body = json.dumps({"prev": prev, "seq": seq, "entry": entry_id, "snapshot": snapshot,
                       "at": published_at.astimezone(timezone.utc).isoformat()}, sort_keys=True, separators=(",", ":"),
                      default=str)
    return hashlib.sha256(body.encode()).hexdigest()


def snapshot_of(e: ResearchEntry) -> dict:
    snap = {"title": e.title, "kind": e.kind, "tier": e.tier, "sport": e.sport, "competition": e.competition,
            "event_id": e.event_id, "event_name": e.event_name, "start_time": e.start_time, "market": e.market,
            "selection": e.selection, "line": e.line, "observed_odds": e.observed_odds, "odds_source": e.odds_source,
            "odds_captured_at": e.odds_captured_at.isoformat() if e.odds_captured_at else None,
            "model": {"name": e.model_name, "probability": e.model_prob, "interval": [e.prob_low, e.prob_high]}
            if e.model_prob is not None else None,
            "rationale": e.rationale, "stats": e.stats or [], "sources": e.sources or [], "legs": e.legs or [],
            "validation_note": e.validation_note, "is_demo": e.is_demo}
    if e.kind == "parlay":
        snap["observed_odds"] = combined_odds(e.legs or [])
    return snap


def publish(session: Session, entry_id: str, actor: AppUser | None, at: datetime | None = None) -> PublishedPick:
    e = _get(session, entry_id)
    if e.status not in ("approved", "scheduled"):
        raise PublishError("only an approved entry can be published")
    if e.approved_by is None:
        raise PublishError("missing approval")
    if problems := compliance_problems(e):
        raise PublishError("; ".join(problems))
    at = at or now()
    last = session.execute(select(PublishedPick).order_by(PublishedPick.seq.desc()).limit(1)).scalar()
    seq, prev = (last.seq + 1, last.hash) if last else (1, "0" * 64)
    snap = snapshot_of(e)
    ev_date = None
    if e.event_id and (ev := session.get(SportEvent, e.event_id)):
        ev_date = ev.event_date
    pick = PublishedPick(seq=seq, entry_id=e.id, kind=e.kind, tier=e.tier, sport=e.sport, competition=e.competition,
                         market=e.market, event_id=e.event_id, event_name=e.event_name, start_time=e.start_time,
                         event_date=ev_date, observed_odds=snap["observed_odds"], published_at=at, is_demo=e.is_demo,
                         snapshot=snap, prev_hash=prev, hash=_hash(prev, seq, e.id, snap, at))
    session.add(pick)
    session.flush()
    e.status, e.published_pick_id, e.updated_at = "published", pick.id, now()
    audit(session, actor.id if actor else None, "entry.publish", "published_pick", pick.id, {"seq": seq, "tier": e.tier})
    if e.tier == "vip":
        for uid in session.execute(select(AppUser.id).where(AppUser.notify_new_research.is_(True),
                                                            AppUser.disabled.is_(False))).scalars():
            session.add(NotificationOutbox(user_id=uid, pick_id=pick.id, created_at=now()))
    return pick


def publish_due(session: Session, at: datetime | None = None) -> list[str]:
    """Publish scheduled entries whose time has come. Idempotent; safe to call from any process."""
    at = at or now()
    ids = []
    for e in session.execute(select(ResearchEntry).where(ResearchEntry.status == "scheduled",
                                                         ResearchEntry.scheduled_for <= at)).scalars().all():
        try:
            publish(session, e.id, None, at)
            ids.append(e.id)
        except PublishError as exc:
            e.validation_note = ((e.validation_note or "") + f"\n[scheduled publish failed] {exc}").strip()
    return ids


def verify_chain(session: Session) -> tuple[bool, int, int | None]:
    prev, n = "0" * 64, 0
    for p in session.execute(select(PublishedPick).order_by(PublishedPick.seq)).scalars():
        n += 1
        if p.prev_hash != prev or p.hash != _hash(prev, p.seq, p.entry_id, p.snapshot, p.published_at):
            return False, n, p.seq
        prev = p.hash
    return True, n, None


# ------------------------------------------------------------------------------ settlement
def _event_result(session: Session, event_id: str | None, market: str, selection: str, line: float | None):
    """(Result, detail) for one single-event selection, or None if the event is not final."""
    ev = session.get(SportEvent, event_id) if event_id else None
    if ev is None or ev.status != "completed" or ev.home_score is None or ev.away_score is None:
        if ev is not None and ev.status in ("cancelled", "abandoned"):
            return Result.VOID, {"status": ev.status}
        return None
    h, a = int(ev.home_score), int(ev.away_score)
    if market == "h2h":
        r = settle_1x2(h, a, {"home": "H", "draw": "D", "away": "A"}[selection])
    elif market == "total":
        r = settle_total(h + a, selection, float(line))
    elif market == "spread":
        r = settle_asian_handicap(h, a, selection, float(line))
    else:
        raise PublishError(f"unsupported market {market}")
    return r, {"home_score": ev.home_score, "away_score": ev.away_score, "event_status": ev.status}


def closing_odds(session: Session, event_id: str | None, market: str, selection: str) -> tuple[float | None, str | None]:
    if not event_id or market != "h2h" or selection not in ("home", "away"):
        return None, None
    ln = session.execute(select(SportEventLine).where(SportEventLine.event_id == event_id, SportEventLine.market == "moneyline",
                                                      SportEventLine.selection == selection,
                                                      SportEventLine.phase == "closing")).scalars().first()
    return (ln.odds_decimal, ln.source_id) if ln and ln.odds_decimal else (None, None)


def current_settlement(session: Session, pick_id: str) -> PickSettlement | None:
    return session.execute(select(PickSettlement).where(PickSettlement.pick_id == pick_id)
                           .order_by(PickSettlement.seq.desc()).limit(1)).scalar()


def _next_settle_seq(session: Session) -> int:
    return (session.execute(select(func.max(PickSettlement.seq))).scalar() or 0) + 1


def compute_settlement(session: Session, pick: PublishedPick) -> tuple[Result, float, dict] | None:
    s = pick.snapshot
    odds = float(s["observed_odds"])
    if pick.kind == "pick":
        res = _event_result(session, pick.event_id, pick.market, s["selection"], s.get("line"))
        if res is None:
            return None
        r, detail = res
        return r, profit(r, odds), detail
    if pick.kind == "parlay":
        total, legs_out = 1.0, []
        lost = False
        for leg in s["legs"]:
            res = _event_result(session, leg["event_id"], leg["market"], leg["selection"], leg.get("line"))
            if res is None:
                return None
            r, d = res
            lo = float(leg["odds"])
            legs_out.append({"event": leg.get("event_name"), "market": leg["market"], "selection": leg["selection"],
                             "result": r.value, **d})
            if r == Result.LOSS:
                lost = True
            elif r == Result.WIN:
                total *= lo
            elif r == Result.HALF_WIN:
                total *= 1 + (lo - 1) / 2
            elif r == Result.HALF_LOSS:
                total *= 0.5
        if lost:
            return Result.LOSS, -1.0, {"legs": legs_out}
        if all(x["result"] in ("push", "void") for x in legs_out):
            return Result.PUSH, 0.0, {"legs": legs_out}
        return (Result.WIN if total > 1 else Result.LOSS), total - 1.0, {"legs": legs_out}
    return None  # plain research entries are not settled


def settle_pick(session: Session, pick: PublishedPick) -> PickSettlement | None:
    if current_settlement(session, pick.id) is not None:
        return None
    out = compute_settlement(session, pick)
    if out is None:
        return None
    r, pnl, detail = out
    c_odds, c_src = closing_odds(session, pick.event_id, pick.market or "", pick.snapshot.get("selection") or "") \
        if pick.kind == "pick" else (None, None)
    st = PickSettlement(seq=_next_settle_seq(session), pick_id=pick.id, outcome=r.value, profit_units=round(pnl, 6),
                        result_detail=detail, closing_odds=c_odds, closing_source=c_src, settled_at=now(), settled_by="auto")
    session.add(st)
    audit(session, None, "pick.settle", "published_pick", pick.id, {"outcome": r.value, "profit": pnl})
    session.flush()
    return st


def settle_due(session: Session) -> int:
    n = 0
    for p in session.execute(select(PublishedPick).where(~PublishedPick.id.in_(select(PickSettlement.pick_id)))).scalars():
        if p.kind in ("pick", "parlay") and settle_pick(session, p):
            n += 1
    return n


def correct_settlement(session: Session, pick_id: str, actor: AppUser, outcome: str, reason: str,
                       profit_units: float | None = None) -> PickSettlement:
    if actor.role != "admin":
        raise PublishError("only an administrator can correct a settlement")
    if not (reason or "").strip():
        raise PublishError("a correction requires a reason")
    pick = session.get(PublishedPick, pick_id)
    if pick is None:
        raise PublishError("pick not found")
    r = Result(outcome)
    old = current_settlement(session, pick_id)
    pnl = profit_units if profit_units is not None else profit(r, float(pick.snapshot["observed_odds"]))
    st = PickSettlement(seq=_next_settle_seq(session), pick_id=pick_id, outcome=r.value, profit_units=round(pnl, 6),
                        result_detail=old.result_detail if old else None, closing_odds=old.closing_odds if old else None,
                        closing_source=old.closing_source if old else None, settled_at=now(), settled_by=actor.id,
                        supersedes_id=old.id if old else None, reason=reason)
    session.add(st)
    audit(session, actor.id, "settlement.correct", "published_pick", pick_id,
          {"from": old.outcome if old else None, "to": r.value, "reason": reason})
    session.flush()
    return st
