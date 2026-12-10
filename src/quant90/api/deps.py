from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from quant90.api import security
from quant90.storage.commercial import AppUser, Subscription
from quant90.storage.db import get_engine, init_db, session_factory

_factory = None


def factory():
    global _factory
    if _factory is None:
        engine = get_engine()
        init_db(engine)
        _factory = session_factory(engine)
    return _factory


def reset_factory() -> None:
    global _factory
    _factory = None


def get_session():
    with factory()() as s:
        yield s


def optional_user(request: Request, session: Session = Depends(get_session)) -> AppUser | None:
    tok = request.cookies.get(security.COOKIE)
    parsed = security.read_token(tok) if tok else None
    if not parsed:
        return None
    user = session.get(AppUser, parsed[0])
    if user is None or user.disabled or user.token_version != parsed[1]:
        return None
    return user


def require_user(user: AppUser | None = Depends(optional_user)) -> AppUser:
    if user is None:
        raise HTTPException(401, "authentication required")
    return user


def require_admin(user: AppUser = Depends(require_user)) -> AppUser:
    if user.role != "admin":
        raise HTTPException(403, "administrator access required")
    return user


def csrf_guard(request: Request) -> None:
    """State-changing browser requests must carry a custom header, which cross-site forms cannot set.
    Combined with SameSite=Lax cookies this blocks cross-site request forgery."""
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-requested-with") != "quant90":
        raise HTTPException(403, "missing X-Requested-With header")


def has_vip(session: Session, user: AppUser | None) -> bool:
    """Server-side entitlement check, evaluated on every request from the database."""
    if user is None:
        return False
    if user.role == "admin":
        return True
    sub = session.get(Subscription, user.id)
    if sub is None or sub.plan_code != "vip" or sub.status not in ("active", "trialing"):
        return False
    if sub.current_period_end is None:
        return sub.provider == "manual"  # open-ended grant by an administrator; never for provider-managed subs
    end = sub.current_period_end if sub.current_period_end.tzinfo else sub.current_period_end.replace(tzinfo=timezone.utc)
    return end > datetime.now(timezone.utc)
