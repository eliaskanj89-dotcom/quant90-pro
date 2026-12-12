"""One bridge run: push research, pull review decisions, release due publications, push settlements, report health."""
from __future__ import annotations

import json
import secrets
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from quant90.bridge.client import BridgeClient, BridgeError
from quant90.services import publishing as P
from quant90.services import rights
from quant90.storage.commercial import AppUser, BridgeAck, PickSettlement, PublishedPick, ResearchEntry
from quant90.storage.db import SportEvent

RIGHTS_MAP = {"permitted": "commercially_permitted", "permitted_conditions": "conditionally_permitted", "research_only": "research_only",
              "pending": "permission_pending", "restricted": "restricted", "unknown": "unknown"}
# worst case wins: one restricted source makes the whole record restricted
RIGHTS_RANK = ["commercially_permitted", "conditionally_permitted", "permission_pending", "research_only", "unknown", "restricted"]
OUT_RESULT = {"win": "win", "loss": "loss", "void": "void", "push": "push", "half_win": "half_win", "half_loss": "half_loss"}


def _now() -> datetime:
    return datetime.now(timezone.utc)



def reviewer(session: Session) -> AppUser:
    """Service identity that records approvals made in the website app. It cannot log in: its password hash is not a valid hash."""
    u = session.execute(select(AppUser).where(AppUser.email == "base44-reviewer@bridge.invalid")).scalar()
    if u:
        return u
    n = _now()
    u = AppUser(email="base44-reviewer@bridge.invalid", password_hash="!" + secrets.token_hex(16), role="admin",
                display_name="Website reviewer (bridge)", date_of_birth=date(1970, 1, 1), country="XX", age_confirmed_at=n,
                terms_accepted_at=n, created_at=n)
    session.add(u)
    session.flush()
    return u


def record_rights(session: Session, e: ResearchEntry) -> str:
    classes = []
    ids = [e.event_id] + [l.get("event_id") for l in (e.legs or [])]
    for eid in dict.fromkeys(i for i in ids if i):
        ev = session.get(SportEvent, eid)
        classes.append(RIGHTS_MAP.get(rights.rights_for(ev.source_id if ev else None).status, "unknown"))
    for src in e.sources or []:
        if src in rights.REGISTRY:
            classes.append(RIGHTS_MAP.get(rights.rights_for(src).status, "unknown"))
    if not classes:
        return "unknown"
    return max(classes, key=RIGHTS_RANK.index)


def to_record(session: Session, e: ResearchEntry) -> dict:
    snap = P.snapshot_of(e)
    odds = snap["observed_odds"]
    legs = [{"event": l.get("event_name", ""), "market": l.get("market", ""), "selection": l.get("selection", ""), "odds": f"{float(l['odds']):.4f}",
             "event_id": l.get("event_id", "")} for l in (e.legs or [])] if e.kind == "parlay" else []
    model = f"{e.model_name} {e.model_version}".strip() if e.model_name else "no model estimate"
    return {"research_ref": e.id, "kind": "parlay" if e.kind == "parlay" else "single", "sport": e.sport, "competition": e.competition,
            "event": e.event_name, "event_start": e.start_time or "", "market": e.market if e.kind != "parlay" else "Parlay",
            "selection": e.selection or ("Combination of " + str(len(legs)) + " legs"), "odds": f"{float(odds):.4f}", "units": f"{float(e.units or 1):.4f}",
            "legs": legs, "tier": e.tier, "rationale_public": e.rationale if e.tier == "free" else "",
            "rationale_vip": e.rationale if e.tier == "vip" else "", "rights_class": record_rights(session, e),
            "data_sources": ", ".join(e.sources or []) or (e.odds_source or ""), "event_id": e.event_id or "",
            "market_code": e.market or "", "line": e.line, "methodology_version": model,
            "validation_status": (e.validation_note or "No validation note: unvalidated, research-only methodology").strip()[:500],
            "limitations": "Hypothetical units. A model estimate, where shown, is not evidence of an edge; closing market prices beat our tested models.",
            "is_demo": bool(e.is_demo)}


def push_research(session: Session, client: BridgeClient) -> dict:
    entries = session.execute(select(ResearchEntry).where(ResearchEntry.status == "in_review", ResearchEntry.kind.in_(["pick", "parlay"]))).scalars().all()
    if not entries:
        return {"sent": 0}
    out = {"sent": len(entries)}
    for i in range(0, len(entries), 100):
        r = client.call("upsert_research", records=[to_record(session, e) for e in entries[i:i + 100]])
        for k in ("created", "updated", "locked"):
            out[k] = out.get(k, 0) + r.get(k, 0)
        out.setdefault("errors", []).extend(r.get("errors", []))
    return out


def pull_decisions(session: Session, client: BridgeClient) -> dict:
    out = {"approved": 0, "scheduled": 0, "rejected": 0, "blocked": []}
    who = reviewer(session)
    for d in client.call("pull_decisions").get("decisions", []):
        e = session.get(ResearchEntry, d["research_ref"])
        if e is None or e.status in ("published",):
            continue
        by = f"{d.get('reviewed_by') or 'unknown reviewer'} (website)"
        try:
            if d["status"] == "rejected" and e.status != "rejected":
                P.reject(session, e.id, who, f"rejected in website by {by}: {d.get('review_note', '')}")
                out["rejected"] += 1
            elif d["status"] in ("approved", "scheduled"):
                if e.status in ("in_review", "draft", "research_pending", "data_incomplete"):
                    P.approve(session, e.id, who)
                    e.validation_note = ((e.validation_note or "") + f"\n[approved in website by {by}]").strip()
                    out["approved"] += 1
                if d["status"] == "scheduled" and d.get("publish_at") and e.status in ("approved", "scheduled"):
                    when = datetime.fromisoformat(d["publish_at"].replace("Z", "+00:00"))
                    if e.scheduled_for is None or e.scheduled_for.replace(tzinfo=timezone.utc) != when:
                        P.schedule(session, e.id, who, when)
                        out["scheduled"] += 1
        except P.PublishError as exc:
            # the engine's own compliance gate disagrees with the website decision: surface it, never publish
            out["blocked"].append({"research_ref": e.id, "reason": str(exc)[:300]})
    return out


def release_and_mark(session: Session, client: BridgeClient) -> dict:
    ids = P.publish_due(session)
    session.flush()
    recs = []
    for e in session.execute(select(ResearchEntry).where(ResearchEntry.status == "published")).scalars():
        if session.get(BridgeAck, (e.id, "published")) is not None:
            continue
        pk = session.get(PublishedPick, e.published_pick_id)
        if pk:
            recs.append({"research_ref": e.id, "published_at": pk.published_at.astimezone(timezone.utc).isoformat(), "ledger_seq": pk.seq, "ledger_hash": pk.hash})
    out = {"released": len(ids), "marked": 0, "errors": []}
    if recs:
        r = client.call("mark_published", records=recs)
        out["errors"] = r.get("errors", [])
        bad = {x["research_ref"] for x in out["errors"]}
        for rec in recs:
            if rec["research_ref"] not in bad:
                session.add(BridgeAck(entry_id=rec["research_ref"], kind="published", status="marked", at=_now()))
                out["marked"] += 1
    return out


def push_settlements(session: Session, client: BridgeClient) -> dict:
    P.settle_due(session)
    session.flush()
    out = {"sent": 0, "booked": 0, "duplicate": 0, "mismatch": [], "review": [], "errors": []}
    recs, by_ref = [], {}
    for e in session.execute(select(ResearchEntry).where(ResearchEntry.status == "published")).scalars():
        if session.get(BridgeAck, (e.id, "published")) is None or session.get(BridgeAck, (e.id, "settled")) is not None:
            continue
        st = session.execute(select(PickSettlement).where(PickSettlement.pick_id == e.published_pick_id).order_by(PickSettlement.seq.desc()).limit(1)).scalar()
        if st is None:
            continue
        d = st.result_detail or {}
        ev = d.get("evidence") or {}
        legs = [x.get("result") for x in d.get("legs", [])] if d.get("legs") else None
        rec = {"research_ref": e.id, "result": OUT_RESULT[st.outcome], "engine_profit_per_unit": round(st.profit_units, 6), "provider": ev.get("source_id") or "stored result",
               "retrieved_at": ev.get("retrieved_at") or st.settled_at.isoformat(), "rules_version": ev.get("rules_version") or P.RULES_VERSION,
               "closing_odds": st.closing_odds, "evidence": {k: v for k, v in d.items() if k != "legs"} | ({"legs": d["legs"]} if d.get("legs") else {})}
        if legs:
            rec["leg_results"] = legs
        recs.append(rec)
        by_ref[e.id] = rec
    out["sent"] = len(recs)
    for i in range(0, len(recs), 100):
        r = client.call("settlements", records=recs[i:i + 100])
        out["booked"] += r.get("booked", 0)
        out["duplicate"] += r.get("duplicate", 0)
        out["mismatch"] += r.get("mismatch", [])
        out["review"] += r.get("review", [])
        out["errors"] += r.get("errors", [])
    flagged = {x["research_ref"]: "mismatch" for x in out["mismatch"]} | {x["research_ref"]: "review" for x in out["review"]}
    failed = {x["research_ref"] for x in out["errors"]}
    for ref in by_ref:
        if ref in failed:
            continue  # retried next run
        session.add(BridgeAck(entry_id=ref, kind="settled", status=flagged.get(ref, "booked"), at=_now()))
    return out


def run_sync(session: Session, client: BridgeClient, interval_minutes: int = 15, runner: str = "local") -> dict:
    """Run every step; one step failing never hides the others. Reports the run to the app as a job heartbeat."""
    started = _now()
    result, errors = {}, []
    for name, fn in (("push_research", push_research), ("pull_decisions", pull_decisions), ("release", release_and_mark), ("settlements", push_settlements)):
        try:
            result[name] = fn(session, client)
            session.commit()
        except BridgeError as e:
            session.rollback()
            errors.append(f"{name}: {e}")
            result[name] = {"error": str(e)}
        except Exception as e:  # noqa: BLE001  an unexpected bug must be reported, not swallowed
            session.rollback()
            errors.append(f"{name}: {type(e).__name__}: {e}")
            result[name] = {"error": f"{type(e).__name__}: {e}"}
    flagged = sum(len(result.get(k, {}).get(f, [])) for k, f in (("settlements", "mismatch"), ("settlements", "review"), ("pull_decisions", "blocked")))
    status = "failed" if len(errors) == 4 else "partial" if errors or flagged else "success"
    detail = "; ".join(errors)[:1000] or (f"{flagged} item(s) need an administrator" if flagged else "ok")
    try:
        client.call("heartbeat", job="bridge-sync", status=status, started_at=started.isoformat(), finished_at=_now().isoformat(), detail=detail,
                    metrics={"interval_minutes": interval_minutes} | json.loads(json.dumps(result, default=str)), runner=runner)
    except BridgeError as e:
        errors.append(f"heartbeat: {e}")
    return {"status": status, "errors": errors, "result": result}
