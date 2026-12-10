"""Administrator workspace API. Every route requires the admin role (checked server-side on every request)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from quant90.api import security
from quant90.api.deps import csrf_guard, get_session, require_admin
from quant90.api.settings import DEFAULTS, get_setting, set_setting
from quant90.mcp_server import tools as T
from quant90.reporting.monitor import issue_counts, open_issues, provider_status
from quant90.services import publishing as P
from quant90.services import rights
from quant90.services.tracker import pick_view, tracker
from quant90.storage.commercial import (AppUser, AuditLog, NotificationOutbox, Plan, PublishedPick, ResearchEntry,
                                        Subscription)
from quant90.storage.db import IngestRun, SportEvent

router = APIRouter(prefix="/api/admin", tags=["admin"],
                   dependencies=[Depends(csrf_guard), Depends(require_admin), Depends(security.rate_limit("admin", 300, 60))])


def _commit(session: Session, fn, *a, **k):
    try:
        out = fn(*a, **k)
        session.commit()
        return out
    except P.PublishError as exc:
        session.rollback()
        raise HTTPException(422, str(exc))


# ------------------------------------------------------------------------------ data inspection
@router.get("/events")
def upcoming(days: int = 7, sport: str | None = None, competition: str | None = None, status: str | None = None,
             session: Session = Depends(get_session)):
    today = date.today()
    q = select(SportEvent).where(SportEvent.event_date.between(today - timedelta(days=2), today + timedelta(days=days)))
    for col, val in ((SportEvent.sport, sport), (SportEvent.competition, competition), (SportEvent.status, status)):
        if val:
            q = q.where(col == val)
    rows = session.execute(q.order_by(SportEvent.event_date, SportEvent.sport).limit(500)).scalars().all()
    return {"events": [{"id": e.id, "sport": e.sport, "competition": e.competition, "date": e.event_date.isoformat(),
                        "start_local": e.start_local, "home": e.home, "away": e.away, "name": e.name, "status": e.status,
                        "home_score": e.home_score, "away_score": e.away_score, "source": e.source_id} for e in rows]}


@router.get("/events/{event_id}")
def inspect_event(event_id: str, session: Session = Depends(get_session)):
    env = T.sport_event_detail(session, event_id)
    if env.get("data") is None:
        raise HTTPException(404, "event not found")
    return env


@router.get("/providers")
def providers(session: Session = Depends(get_session)):
    return {"providers": provider_status(session), "issue_counts": issue_counts(session), "open_issues": open_issues(session, 50)}


@router.get("/runs")
def runs(limit: int = Query(60, le=300), session: Session = Depends(get_session)):
    rows = session.execute(select(IngestRun).order_by(IngestRun.started_at.desc()).limit(limit)).scalars().all()
    return {"runs": [{"source": r.source_id, "started_at": r.started_at.isoformat(), "status": r.status, "rows_in": r.rows_in,
                      "rows_written": r.rows_written, "error": (r.detail or {}).get("error")} for r in rows]}


@router.get("/models")
def model_list():
    return {"models": T.SPORT_MODELS}


@router.post("/models/{name}/run", dependencies=[Depends(security.rate_limit("model_run", 6, 60))])
def run_model(name: str, session: Session = Depends(get_session)):
    return T.run_sport_model(session, name)


# ------------------------------------------------------------------------------ research entries
class EntryIn(BaseModel):
    kind: str = Field(pattern="^(pick|parlay|research)$")
    title: str = Field(min_length=3, max_length=160)
    event_id: str | None = None
    sport: str
    competition: str
    event_name: str
    start_time: str | None = None
    market: str | None = None
    selection: str | None = None
    line: float | None = None
    model_version: str | None = None
    units: float = Field(1.0, gt=0, le=100)
    observed_odds: float | None = None
    odds_source: str | None = None
    odds_captured_at: datetime | None = None
    model_name: str | None = None
    model_prob: float | None = None
    prob_low: float | None = None
    prob_high: float | None = None
    rationale: str = ""
    stats: list[dict] | None = None
    sources: list[str] | None = None
    legs: list[dict] | None = None
    tier: str = Field("vip", pattern="^(free|vip)$")
    validation_note: str | None = None


def _entry_out(e: ResearchEntry, session: Session | None = None) -> dict:
    d = {c.name: getattr(e, c.name) for c in e.__table__.columns}
    for k, v in list(d.items()):
        if isinstance(v, datetime):
            d[k] = v.isoformat()
    d["problems"] = P.compliance_problems(e, session)
    if session is not None:
        d["lifecycle"] = P.lifecycle_of(session, e)
        d["rights"] = [{"source": sid, "status": rights.rights_for(sid).status} for sid in
                       dict.fromkeys([(session.get(SportEvent, e.event_id).source_id if e.event_id and session.get(SportEvent, e.event_id) else None)]
                                     + list(e.sources or [])) if sid]
        d["validation_status"] = "documented estimate" if e.model_prob is not None and (e.validation_note or "").strip() else \
            ("estimate without validation note" if e.model_prob is not None else "no model estimate")
    return d


@router.get("/entries")
def list_entries(status: str | None = None, session: Session = Depends(get_session)):
    q = select(ResearchEntry).order_by(ResearchEntry.updated_at.desc()).limit(300)
    if status:
        q = q.where(ResearchEntry.status == status)
    return {"entries": [_entry_out(e, session) for e in session.execute(q).scalars()]}


@router.post("/entries", status_code=201)
def create_entry(body: EntryIn, request: Request, admin: AppUser = Depends(require_admin), session: Session = Depends(get_session)):
    now = datetime.now(timezone.utc)
    if body.event_id and session.get(SportEvent, body.event_id) is None:
        raise HTTPException(422, "event_id does not exist")
    e = ResearchEntry(**body.model_dump(), created_by=admin.id, created_at=now, updated_at=now, status="draft",
                      is_demo=False)
    session.add(e)
    session.flush()
    P.audit(session, admin.id, "entry.create", "research_entry", e.id, None, security.client_ip(request))
    session.commit()
    return _entry_out(e, session)


@router.put("/entries/{entry_id}")
def edit_entry(entry_id: str, body: EntryIn, admin: AppUser = Depends(require_admin), session: Session = Depends(get_session)):
    e = _commit(session, P.update_entry, session, entry_id, admin, body.model_dump())
    return _entry_out(e, session)


@router.get("/entries/{entry_id}/check")
def check_entry(entry_id: str, session: Session = Depends(get_session)):
    e = session.get(ResearchEntry, entry_id)
    if e is None:
        raise HTTPException(404, "not found")
    return {"problems": P.compliance_problems(e, session), "ok": not P.compliance_problems(e, session)}


@router.delete("/entries/{entry_id}")
def delete_entry(entry_id: str, admin: AppUser = Depends(require_admin), session: Session = Depends(get_session)):
    e = session.get(ResearchEntry, entry_id)
    if e is None:
        raise HTTPException(404, "not found")
    if e.status == "published":
        raise HTTPException(409, "published entries are permanent")
    P.audit(session, admin.id, "entry.delete", "research_entry", e.id, {"title": e.title, "status": e.status})
    session.delete(e)
    session.commit()
    return {"ok": True}


class ActionIn(BaseModel):
    reason: str | None = None
    when: datetime | None = None


@router.post("/entries/{entry_id}/{action}")
def entry_action(entry_id: str, action: str, body: ActionIn | None = None, admin: AppUser = Depends(require_admin),
                 session: Session = Depends(get_session)):
    body = body or ActionIn()
    if action == "submit":
        e = _commit(session, P.submit_for_review, session, entry_id, admin)
    elif action in ("research_pending", "data_incomplete", "draft"):
        e = _commit(session, P.set_state, session, entry_id, admin, action)
    elif action == "approve":
        e = _commit(session, P.approve, session, entry_id, admin)
    elif action == "reject":
        e = _commit(session, P.reject, session, entry_id, admin, body.reason or "no reason given")
    elif action == "schedule":
        if body.when is None:
            raise HTTPException(422, "when is required")
        e = _commit(session, P.schedule, session, entry_id, admin, body.when)
    elif action == "publish":
        _commit(session, P.publish, session, entry_id, admin)
        e = session.get(ResearchEntry, entry_id)
    else:
        raise HTTPException(404, "unknown action")
    return _entry_out(e, session)


# ------------------------------------------------------------------------------ published record
@router.get("/picks")
def admin_picks(session: Session = Depends(get_session)):
    rows = session.execute(select(PublishedPick).order_by(PublishedPick.seq.desc()).limit(300)).scalars().all()
    return {"picks": [pick_view(session, p, detail=True) for p in rows], "tracker": tracker(session, include_demo=True)}


class CorrectIn(BaseModel):
    outcome: str = Field(pattern="^(win|half_win|push|half_loss|loss|void)$")
    reason: str = Field(min_length=5)


@router.post("/picks/{pick_id}/correct")
def correct(pick_id: str, body: CorrectIn, admin: AppUser = Depends(require_admin), session: Session = Depends(get_session)):
    st = _commit(session, P.correct_settlement, session, pick_id, admin, body.outcome, body.reason)
    return {"settlement_id": st.id, "outcome": st.outcome, "supersedes": st.supersedes_id}


@router.get("/review-queue")
def review_queue(session: Session = Depends(get_session)):
    return {"queue": P.review_queue(session)}


@router.get("/disputes")
def disputes(session: Session = Depends(get_session)):
    return {"disputes": P.disputes(session)}


@router.post("/settle")
def settle(session: Session = Depends(get_session)):
    n = P.settle_due(session)
    session.commit()
    return {"settled": n}


@router.get("/chain")
def chain(session: Session = Depends(get_session)):
    ok, n, bad = P.verify_chain(session)
    return {"intact": ok, "records": n, "first_bad_seq": bad}


# ------------------------------------------------------------------------------ customers
@router.get("/users")
def users(q: str | None = None, session: Session = Depends(get_session)):
    stmt = select(AppUser, Subscription).join(Subscription, Subscription.user_id == AppUser.id, isouter=True) \
        .order_by(AppUser.created_at.desc()).limit(300)
    if q:
        stmt = stmt.where(AppUser.email.contains(q.lower()))
    return {"users": [{"id": u.id, "email": u.email, "role": u.role, "country": u.country, "disabled": u.disabled,
                       "created_at": u.created_at.isoformat(), "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                       "plan": s.plan_code if s else "free", "status": s.status if s else "none", "provider": s.provider if s else "none",
                       "period_end": s.current_period_end.isoformat() if s and s.current_period_end else None}
                      for u, s in session.execute(stmt).all()]}


class UserPatch(BaseModel):
    disabled: bool | None = None
    role: str | None = Field(None, pattern="^(member|admin)$")


@router.patch("/users/{user_id}")
def patch_user(user_id: str, body: UserPatch, admin: AppUser = Depends(require_admin), session: Session = Depends(get_session)):
    u = session.get(AppUser, user_id)
    if u is None:
        raise HTTPException(404, "not found")
    if u.id == admin.id and (body.disabled or body.role == "member"):
        raise HTTPException(409, "you cannot disable or demote your own account")
    changes = {}
    if body.disabled is not None:
        u.disabled = body.disabled
        u.token_version += 1
        changes["disabled"] = body.disabled
    if body.role is not None:
        u.role = body.role
        u.token_version += 1
        changes["role"] = body.role
    P.audit(session, admin.id, "user.update", "app_user", u.id, changes)
    session.commit()
    return {"ok": True}


class SubIn(BaseModel):
    plan: str = Field(pattern="^(free|vip)$")
    status: str = Field(pattern="^(none|trialing|active|past_due|canceled)$")
    period_end: datetime | None = None


@router.post("/users/{user_id}/subscription")
def set_subscription(user_id: str, body: SubIn, admin: AppUser = Depends(require_admin), session: Session = Depends(get_session)):
    sub = session.get(Subscription, user_id)
    if sub is None:
        raise HTTPException(404, "not found")
    if sub.provider == "stripe":
        raise HTTPException(409, "this subscription is managed by Stripe; change it there")
    sub.plan_code, sub.status, sub.current_period_end = body.plan, body.status, body.period_end
    sub.provider = "manual" if body.plan == "vip" else "none"
    sub.updated_at = datetime.now(timezone.utc)
    P.audit(session, admin.id, "subscription.set", "subscription", user_id, body.model_dump(mode="json"))
    session.commit()
    return {"ok": True}


# ------------------------------------------------------------------------------ business
class PriceIn(BaseModel):
    price_cents: int = Field(ge=0, le=100000)
    provider_price_id: str | None = Field(None, max_length=80)


@router.get("/plans")
def plans(session: Session = Depends(get_session)):
    return {"plans": [{"code": p.code, "name": p.name, "price_cents": p.price_cents, "currency": p.currency,
                       "interval": p.interval, "provider_price_id": p.provider_price_id}
                      for p in session.execute(select(Plan)).scalars()]}


@router.put("/plans/{code}")
def set_price(code: str, body: PriceIn, admin: AppUser = Depends(require_admin), session: Session = Depends(get_session)):
    p = session.get(Plan, code)
    if p is None:
        raise HTTPException(404, "not found")
    if code == "free" and body.price_cents != 0:
        raise HTTPException(422, "the free plan costs 0")
    old = p.price_cents
    p.price_cents, p.provider_price_id, p.updated_at = body.price_cents, body.provider_price_id, datetime.now(timezone.utc)
    P.audit(session, admin.id, "plan.price", "plan", code, {"from": old, "to": body.price_cents})
    session.commit()
    return {"ok": True, "note": "A new price takes effect for new Stripe subscriptions only after a matching Stripe price id is set."}


@router.get("/settings")
def get_settings(session: Session = Depends(get_session)):
    return {k: get_setting(session, k) for k in DEFAULTS}


@router.put("/settings")
def put_settings(body: dict, admin: AppUser = Depends(require_admin), session: Session = Depends(get_session)):
    for k, v in body.items():
        if k not in DEFAULTS or type(v) is not type(DEFAULTS[k]):
            raise HTTPException(422, f"invalid setting {k}")
        if k == "min_age" and not (18 <= v <= 25):
            raise HTTPException(422, "min_age must be between 18 and 25")
        set_setting(session, k, v)
    P.audit(session, admin.id, "settings.update", "app_setting", None, body)
    session.commit()
    return {k: get_setting(session, k) for k in DEFAULTS}


@router.get("/metrics")
def metrics(session: Session = Depends(get_session)):
    now = datetime.now(timezone.utc)
    users_n = session.scalar(select(func.count(AppUser.id)))
    new30 = session.scalar(select(func.count(AppUser.id)).where(AppUser.created_at >= now - timedelta(days=30)))
    vip = [s for s in session.execute(select(Subscription)).scalars() if s.plan_code == "vip" and s.status in ("active", "trialing")]
    price = session.get(Plan, "vip").price_cents
    by_provider: dict[str, int] = {}
    for s in vip:
        by_provider[s.provider] = by_provider.get(s.provider, 0) + 1
    paying = by_provider.get("stripe", 0)
    return {"users": users_n, "signups_last_30_days": new30, "active_vip": len(vip), "vip_by_provider": by_provider,
            "vip_price_cents": price,
            "recurring_revenue_cents": paying * price,
            "revenue_note": "Counts only Stripe-managed subscriptions. Manually granted VIP access is not revenue. "
                            "Payments are not activated, so this is 0 until they are.",
            "published_picks": session.scalar(select(func.count(PublishedPick.id))),
            "entries_by_status": dict(session.execute(select(ResearchEntry.status, func.count()).group_by(ResearchEntry.status)).all()),
            "notification_outbox_pending": session.scalar(select(func.count(NotificationOutbox.id)).where(
                NotificationOutbox.status == "pending_no_sender")),
            "tracker": tracker(session, include_demo=True)["overall"]}


@router.get("/audit")
def audit_log(limit: int = Query(100, le=500), action: str | None = None, session: Session = Depends(get_session)):
    q = select(AuditLog).order_by(AuditLog.at.desc()).limit(limit)
    if action:
        q = q.where(AuditLog.action == action)
    return {"audit": [{"at": a.at.isoformat(), "actor": a.actor_id, "action": a.action, "entity": a.entity,
                       "entity_id": a.entity_id, "detail": a.detail, "ip": a.ip} for a in session.execute(q).scalars()]}
