from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from quant90.api import security
from quant90.api.deps import csrf_guard, get_session, has_vip, require_user
from quant90.api.settings import get_setting
from quant90.services.publishing import audit
from quant90.storage.commercial import AppUser, Subscription

router = APIRouter(prefix="/api/auth", tags=["auth"], dependencies=[Depends(csrf_guard)])
MAX_FAILS, LOCK_MINUTES = 5, 15


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    display_name: str | None = Field(None, max_length=80)
    date_of_birth: date
    country: str = Field(pattern=r"^[A-Za-z]{2}$")
    confirm_age: bool
    accept_terms: bool


class LoginIn(BaseModel):
    # lenient on purpose: login only looks the address up; registration validates it strictly
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(max_length=128)


def age_on(dob: date, today: date) -> int:
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _set_cookie(resp: Response, user: AppUser) -> None:
    resp.set_cookie(security.COOKIE, security.make_token(user.id, user.token_version), max_age=security.SESSION_SECONDS,
                    httponly=True, samesite="lax", secure=security.is_production(), path="/")


def user_out(session: Session, u: AppUser) -> dict:
    sub = session.get(Subscription, u.id)
    return {"id": u.id, "email": u.email, "display_name": u.display_name, "role": u.role,
            "plan": sub.plan_code if sub else "free", "subscription_status": sub.status if sub else "none",
            "current_period_end": sub.current_period_end.isoformat() if sub and sub.current_period_end else None,
            "vip_access": has_vip(session, u), "notify_new_research": u.notify_new_research}


@router.post("/register", status_code=201, dependencies=[Depends(security.rate_limit("register", 5, 3600))])
def register(body: RegisterIn, request: Request, response: Response, session: Session = Depends(get_session)):
    if not get_setting(session, "registration_open"):
        raise HTTPException(403, "registration is closed")
    if not (body.confirm_age and body.accept_terms):
        raise HTTPException(422, "you must confirm your age and accept the terms")
    min_age = int(get_setting(session, "min_age"))
    if age_on(body.date_of_birth, date.today()) < min_age:
        raise HTTPException(403, f"you must be at least {min_age} years old")
    country = body.country.upper()
    if country in set(get_setting(session, "blocked_countries")):
        raise HTTPException(403, "registration is not available in your country")
    if (problem := security.password_problem(body.password, body.email)):
        raise HTTPException(422, problem)
    email = body.email.lower()
    if session.execute(select(AppUser.id).where(AppUser.email == email)).first():
        raise HTTPException(409, "an account with this email already exists")
    now = datetime.now(timezone.utc)
    u = AppUser(email=email, password_hash=security.hash_password(body.password), display_name=body.display_name,
                date_of_birth=body.date_of_birth, country=country, age_confirmed_at=now, terms_accepted_at=now,
                created_at=now)
    session.add(u)
    session.flush()
    session.add(Subscription(user_id=u.id, plan_code="free", status="none", updated_at=now))
    audit(session, u.id, "user.register", "app_user", u.id, {"country": country}, security.client_ip(request))
    session.commit()
    _set_cookie(response, u)
    return user_out(session, u)


@router.post("/login", dependencies=[Depends(security.rate_limit("login", 10, 60))])
def login(body: LoginIn, request: Request, response: Response, session: Session = Depends(get_session)):
    u = session.execute(select(AppUser).where(AppUser.email == body.email.lower())).scalar()
    now = datetime.now(timezone.utc)
    if u is not None and u.locked_until and (u.locked_until if u.locked_until.tzinfo else u.locked_until.replace(tzinfo=timezone.utc)) > now:
        raise HTTPException(429, "account temporarily locked; try again later")
    ok = security.verify_password(body.password, u.password_hash if u else None)
    if not ok or u is None or u.disabled:
        if u is not None:
            u.failed_logins += 1
            if u.failed_logins >= MAX_FAILS:
                u.locked_until, u.failed_logins = now + timedelta(minutes=LOCK_MINUTES), 0
                audit(session, u.id, "user.locked", "app_user", u.id, None, security.client_ip(request))
            session.commit()
        raise HTTPException(401, "invalid email or password")  # same message for unknown user, bad password, disabled
    u.failed_logins, u.locked_until, u.last_login_at = 0, None, now
    audit(session, u.id, "user.login", "app_user", u.id, None, security.client_ip(request))
    session.commit()
    _set_cookie(response, u)
    return user_out(session, u)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(security.COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: AppUser = Depends(require_user), session: Session = Depends(get_session)):
    return user_out(session, user)


class PrefsIn(BaseModel):
    notify_new_research: bool | None = None
    display_name: str | None = Field(None, max_length=80)


@router.patch("/me")
def update_me(body: PrefsIn, user: AppUser = Depends(require_user), session: Session = Depends(get_session)):
    if body.notify_new_research is not None:
        user.notify_new_research = body.notify_new_research
    if body.display_name is not None:
        user.display_name = body.display_name
    session.commit()
    return user_out(session, user)


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(max_length=128)


@router.post("/password", dependencies=[Depends(security.rate_limit("password", 5, 300))])
def change_password(body: PasswordIn, response: Response, request: Request, user: AppUser = Depends(require_user),
                    session: Session = Depends(get_session)):
    if not security.verify_password(body.current_password, user.password_hash):
        raise HTTPException(403, "current password is incorrect")
    if (problem := security.password_problem(body.new_password, user.email)):
        raise HTTPException(422, problem)
    user.password_hash = security.hash_password(body.new_password)
    user.token_version += 1  # signs out every other session
    audit(session, user.id, "user.password_change", "app_user", user.id, None, security.client_ip(request))
    session.commit()
    _set_cookie(response, user)
    return {"ok": True}
