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

from quant90.services import rights
from quant90.core.settlement import Result, profit, settle_1x2, settle_asian_handicap, settle_total
from quant90.storage.commercial import (AuditLog, AppUser, NotificationOutbox, PickSettlement, PublishedPick,
                                        ResearchEntry)
from quant90.storage.db import SportEvent, SportEventLine

# Phrases that promise or imply certain outcomes. Blocked at approval and publication.
BANNED = re.compile(r"\b(guarantee[sd]?|guaranteed|sure\s*(win|thing|bet)|risk[- ]?free|can'?t lose|cannot lose|"
                    r"lock(ed)?\s*(of the day|pick)?|free money|100\s*%\s*(win|certain)|fixed match)\b", re.I)
MARKETS = {"h2h", "total", "spread", "parlay"}
EDITABLE = {"draft", "in_review", "rejected", "research_pending", "data_incomplete"}


def now() -> datetime:
    return datetime.now(timezone.utc)


def audit(session: Session, actor_id: str | None, action: str, entity: str, entity_id: str | None, detail=None,
          ip: str | None = None) -> None:
    session.add(AuditLog(at=now(), actor_id=actor_id, action=action, entity=entity, entity_id=entity_id, detail=detail,
                         ip=ip))


class PublishError(ValueError):
    pass


# ------------------------------------------------------------------------------ validation
def compliance_problems(e: ResearchEntry, session: Session | None = None) -> list[str]:
    p: list[str] = []
    text = " ".join(filter(None, [e.title, e.rationale, e.validation_note]))
    if m := BANNED.search(text):
        p.append(f"wording promises or implies a certain outcome: '{m.group(0)}'")
    if (e.rationale or "").strip() and not e.sources:
        p.append("an explanation needs at least one listed data source")
    if not e.units or e.units <= 0 or e.units > 100:
        p.append("hypothetical units must be greater than 0 and at most 100")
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
    if not e.is_demo:
        p += rights_problems(e, session)
    if not e.is_demo and e.model_prob is not None and not (e.validation_note or "").strip():
        p.append("a validation note is required when a model estimate is shown (what out-of-sample evidence exists)")
    return p


def rights_problems(e: ResearchEntry, session: Session | None) -> list[str]:
    """Data-rights gate: every event a publication rests on must come from a source cleared for commercial output."""
    ids = [e.event_id] + [l.get("event_id") for l in (e.legs or [])]
    out = []
    if session is not None:
        for eid in dict.fromkeys(i for i in ids if i):
            ev = session.get(SportEvent, eid)
            if ev is not None and not rights.commercial_ok(ev.source_id):
                r = rights.rights_for(ev.source_id)
                out.append(f"data rights: event source '{ev.source_id}' is {r.status}; it cannot feed commercial output")
    for src in e.sources or []:
        if src in rights.REGISTRY and not rights.commercial_ok(src):
            out.append(f"data rights: listed source '{src}' is {rights.rights_for(src).status}")
    return out


def combined_odds(legs: list[dict]) -> float:
    o = 1.0
    for leg in legs:
        o *= float(leg["odds"])
    return round(o, 4)


# ------------------------------------------------------------------------------ workflow
LIFECYCLE = ("draft", "research_pending", "data_incomplete", "in_review", "approved", "scheduled", "published", "rejected")
PRE_REVIEW = {"draft", "research_pending", "data_incomplete", "rejected"}


def lifecycle_of(session: Session, e: ResearchEntry) -> str:
    """Full lifecycle label: stored workflow state before publication, then derived from the permanent record."""
    if e.status != "published" or not e.published_pick_id:
        return "awaiting_review" if e.status == "in_review" else e.status
    pick = session.get(PublishedPick, e.published_pick_id)
    st = pick_status(session, pick)["status"] if pick else "pending"
    rows = session.execute(select(func.count()).select_from(PickSettlement).where(PickSettlement.pick_id == e.published_pick_id)).scalar()
    if st == "disputed":
        return "disputed"
    if rows and rows > 1:
        return "corrected"
    return "settled" if rows else "pending_settlement"


def set_state(session: Session, entry_id: str, actor: AppUser, state: str) -> ResearchEntry:
    if state not in ("draft", "research_pending", "data_incomplete"):
        raise PublishError("state must be draft, research_pending or data_incomplete")
    e = _get(session, entry_id)
    if e.status not in PRE_REVIEW:
        raise PublishError(f"cannot change state of an entry in status {e.status}")
    e.status, e.updated_at = state, now()
    audit(session, actor.id, "entry.state", "research_entry", e.id, {"state": state})
    return e


def _get(session: Session, entry_id: str) -> ResearchEntry:
    e = session.get(ResearchEntry, entry_id)
    if e is None:
        raise PublishError("entry not found")
    return e


def submit_for_review(session: Session, entry_id: str, actor: AppUser) -> ResearchEntry:
    e = _get(session, entry_id)
    if e.status not in PRE_REVIEW:
        raise PublishError(f"cannot submit an entry in status {e.status}")
    e.status, e.updated_at = "in_review", now()
    audit(session, actor.id, "entry.submit", "research_entry", e.id)
    return e


def approve(session: Session, entry_id: str, actor: AppUser) -> ResearchEntry:
    e = _get(session, entry_id)
    if actor.role != "admin":
        raise PublishError("only an administrator can approve")
    if e.status not in ("in_review", "draft", "research_pending", "data_incomplete"):
        raise PublishError(f"cannot approve an entry in status {e.status}")
    if problems := compliance_problems(e, session):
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
            "selection": e.selection, "line": e.line, "units": float(e.units or 1.0), "observed_odds": e.observed_odds, "odds_source": e.odds_source,
            "odds_captured_at": e.odds_captured_at.isoformat() if e.odds_captured_at else None,
            "model": {"name": e.model_name, "version": e.model_version, "probability": e.model_prob, "interval": [e.prob_low, e.prob_high]}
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
    if problems := compliance_problems(e, session):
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
RULES_VERSION = "2026-12-10.1"
RULES = {"h2h": "Moneyline on the final score; football uses 90 minutes plus stoppage time (no extra time); two-way sports use the "
                "final score including overtime; a tie in a two-way sport is a push.",
         "total": "Over/under on combined final score with the same time basis; whole lines can push, quarter lines split in two halves.",
         "spread": "Handicap applied to the chosen side on the final score; whole lines can push, quarter lines split in two halves."}
NO_DRAW_SPORTS = {"american_football", "basketball", "baseball", "ice_hockey"}
SUPPORTED_SETTLEMENT = {"h2h", "total", "spread"}


def _conflicting_result(session: Session, ev: SportEvent) -> str | None:
    """Another stored record of the same match (same sport, competition, date, teams) with a different score."""
    others = session.execute(select(SportEvent).where(
        SportEvent.id != ev.id, SportEvent.sport == ev.sport, SportEvent.competition == ev.competition,
        SportEvent.event_date == ev.event_date, SportEvent.home == ev.home, SportEvent.away == ev.away,
        SportEvent.status == "completed")).scalars().all()
    for o in others:
        if (o.home_score, o.away_score) != (ev.home_score, ev.away_score):
            return f"conflicting final scores between sources {ev.source_id} and {o.source_id}"
    return None


def _event_result(session: Session, event_id: str | None, market: str, selection: str, line: float | None):
    """Return (Result, detail) when the event is final, ('postponed', detail) when postponed, ('review', detail)
    when the data cannot be trusted or the market is unsupported, or None while the event is simply not final."""
    ev = session.get(SportEvent, event_id) if event_id else None
    if market not in SUPPORTED_SETTLEMENT:
        return "review", {"reason": f"market '{market}' has no automatic settlement rule"}
    if ev is None:
        return "review", {"reason": "the selection is not linked to a stored event with an authorised result"}
    if ev.status in ("cancelled", "abandoned"):
        return Result.VOID, {"event_status": ev.status}
    if ev.status == "postponed":
        return "postponed", {"event_status": ev.status}
    if ev.status != "completed":
        return None
    if ev.home_score is None or ev.away_score is None:
        return "review", {"reason": "event marked final but the score is missing"}
    h, a = int(ev.home_score), int(ev.away_score)
    if market == "h2h":
        if selection not in ("home", "draw", "away"):
            return "review", {"reason": f"unknown selection '{selection}'"}
        if selection == "draw" and ev.sport in NO_DRAW_SPORTS:
            return "review", {"reason": "draw selection on a sport that has no draw market"}
        if h == a and ev.sport in NO_DRAW_SPORTS:
            r = Result.PUSH  # tie on a two-way moneyline: stake returned
        else:
            r = settle_1x2(h, a, {"home": "H", "draw": "D", "away": "A"}[selection])
    elif market == "total":
        if line is None or selection not in ("over", "under"):
            return "review", {"reason": "total needs a line and over/under"}
        r = settle_total(h + a, selection, float(line))
    else:
        if line is None or selection not in ("home", "away"):
            return "review", {"reason": "spread needs a line and a side"}
        r = settle_asian_handicap(h, a, selection, float(line))
    conflict = _conflicting_result(session, ev)
    if conflict:
        return "review", {"reason": conflict}
    return r, {"home_score": ev.home_score, "away_score": ev.away_score, "event_status": ev.status,
               "evidence": {"source_id": ev.source_id, "event_id": ev.id, "retrieved_at": ev.retrieved_at.isoformat() if ev.retrieved_at else None,
                            "rules_version": RULES_VERSION, "rule": RULES.get(market, ""), "regulation_time_only": ev.sport == "football"}}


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


STALE_AFTER_DAYS = 3


def _leg_outcome(r: Result, lo: float) -> float:
    """Multiplier of the parlay stake contributed by one leg."""
    return {Result.WIN: lo, Result.HALF_WIN: 1 + (lo - 1) / 2, Result.PUSH: 1.0, Result.VOID: 1.0,
            Result.HALF_LOSS: 0.5, Result.LOSS: 0.0}[r]


def evaluate_pick(session: Session, pick: PublishedPick, today: date | None = None) -> dict:
    """Pure evaluation of one published selection from stored results.

    Returns {"state": settled|pending|postponed|partial|review, "result": Result|None, "profit": float|None,
             "detail": dict, "reasons": [str]}.
    Rules: a parlay with any lost leg is lost at once (the other legs cannot rescue it); void/pushed legs drop out
    at price 1.0; half results scale the leg; a parlay with unresolved legs and no lost leg is 'partial' when at
    least one leg is final, otherwise 'pending'. Anything the data cannot settle reliably is 'review'."""
    today = today or datetime.now(timezone.utc).date()
    s = pick.snapshot
    odds = float(s["observed_odds"])
    if pick.kind == "pick":
        res = _event_result(session, pick.event_id, pick.market or "", s.get("selection") or "", s.get("line"))
        if res is None:
            late = pick.event_date and (today - pick.event_date).days > STALE_AFTER_DAYS
            if late:
                return {"state": "review", "result": None, "profit": None, "detail": {},
                        "reasons": [f"no final result more than {STALE_AFTER_DAYS} days after the event date"]}
            return {"state": "pending", "result": None, "profit": None, "detail": {}, "reasons": []}
        r, detail = res
        if r == "review":
            return {"state": "review", "result": None, "profit": None, "detail": {}, "reasons": [detail["reason"]]}
        if r == "postponed":
            return {"state": "postponed", "result": None, "profit": None, "detail": detail, "reasons": []}
        return {"state": "settled", "result": r, "profit": profit(r, odds), "detail": detail, "reasons": []}
    if pick.kind == "parlay":
        legs_out, reasons = [], []
        mult, lost = 1.0, False
        unresolved = postponed = 0
        for leg in s["legs"]:
            res = _event_result(session, leg["event_id"], leg["market"], leg["selection"], leg.get("line"))
            base = {"event": leg.get("event_name"), "market": leg["market"], "selection": leg["selection"]}
            if res is None:
                unresolved += 1
                legs_out.append(base | {"result": "pending"})
                continue
            r, d = res
            if r == "review":
                reasons.append(f"leg '{leg.get('event_name')}': {d['reason']}")
                legs_out.append(base | {"result": "review"})
                continue
            if r == "postponed":
                postponed += 1
                legs_out.append(base | {"result": "postponed"})
                continue
            legs_out.append(base | {"result": r.value} | d)
            if r == Result.LOSS:
                lost = True
            mult *= _leg_outcome(r, float(leg["odds"]))
        if lost:
            return {"state": "settled", "result": Result.LOSS, "profit": -1.0, "detail": {"legs": legs_out}, "reasons": []}
        if reasons:
            return {"state": "review", "result": None, "profit": None, "detail": {"legs": legs_out}, "reasons": reasons}
        done = sum(x["result"] not in ("pending", "postponed") for x in legs_out)
        if unresolved or postponed:
            st = "postponed" if postponed and not unresolved else ("partial" if done else "pending")
            return {"state": st, "result": None, "profit": None, "detail": {"legs": legs_out, "legs_final": done,
                                                                              "legs_total": len(legs_out)}, "reasons": []}
        if all(x["result"] in ("push", "void") for x in legs_out):
            return {"state": "settled", "result": Result.PUSH, "profit": 0.0, "detail": {"legs": legs_out}, "reasons": []}
        r = Result.WIN if mult > 1 else (Result.PUSH if abs(mult - 1) < 1e-12 else Result.HALF_LOSS if mult > 0 else Result.LOSS)
        return {"state": "settled", "result": r, "profit": mult - 1.0, "detail": {"legs": legs_out}, "reasons": []}
    return {"state": "pending", "result": None, "profit": None, "detail": {}, "reasons": []}


def compute_settlement(session: Session, pick: PublishedPick) -> tuple[Result, float, dict] | None:
    ev = evaluate_pick(session, pick)
    if ev["state"] != "settled":
        return None
    return ev["result"], ev["profit"], ev["detail"]


def pick_status(session: Session, pick: PublishedPick) -> dict:
    """Customer-facing status: settled outcome from the ledger, otherwise pending/postponed/partial/review."""
    st = current_settlement(session, pick.id)
    if st is not None:
        if st.settled_by == "auto" and disputed_reason(session, pick, st):
            return {"status": "disputed", "reasons": [disputed_reason(session, pick, st)]}
        return {"status": st.outcome, "reasons": []}
    ev = evaluate_pick(session, pick)
    return {"status": ev["state"], "reasons": ev["reasons"], "legs_final": ev["detail"].get("legs_final"),
            "legs_total": ev["detail"].get("legs_total")}


def disputed_reason(session: Session, pick: PublishedPick, st: PickSettlement) -> str | None:
    """An automatic settlement whose source result has since changed (official correction, restated score)."""
    ev = evaluate_pick(session, pick)
    if ev["state"] == "settled" and ev["result"].value != st.outcome:
        return f"source result now implies '{ev['result'].value}' but the ledger holds '{st.outcome}'"
    if ev["state"] == "review":
        return "; ".join(ev["reasons"]) or "source data changed"
    return None


def disputes(session: Session) -> list[dict]:
    out = []
    for p in session.execute(select(PublishedPick).where(PublishedPick.id.in_(select(PickSettlement.pick_id)))).scalars():
        st = current_settlement(session, p.id)
        if st and st.settled_by == "auto" and (why := disputed_reason(session, p, st)):
            out.append({"pick_id": p.id, "seq": p.seq, "event_name": p.event_name, "ledger_outcome": st.outcome, "reason": why})
    return out


def review_queue(session: Session) -> list[dict]:
    """Unsettled selections that need a human: unsupported market, missing score, no event link or stale result."""
    out = []
    for p in session.execute(select(PublishedPick).where(~PublishedPick.id.in_(select(PickSettlement.pick_id)))
                             .order_by(PublishedPick.seq)).scalars():
        if p.kind not in ("pick", "parlay"):
            continue
        ev = evaluate_pick(session, p)
        if ev["state"] == "review":
            out.append({"pick_id": p.id, "seq": p.seq, "event_name": p.event_name, "published_at": p.published_at.isoformat(),
                        "reasons": ev["reasons"]})
    return out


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
