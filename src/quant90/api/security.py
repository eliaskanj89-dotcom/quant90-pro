"""Authentication primitives built on established libraries: argon2-cffi (Argon2id) and PyJWT.

Sessions are signed JWTs in an HttpOnly, SameSite=Lax cookie. The token carries only the user id and a
token version; role and subscription are always re-read from the database, so a revoked, downgraded or
expired membership takes effect on the next request.
"""
from __future__ import annotations

import os
import secrets
import time
from collections import defaultdict, deque

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import HTTPException, Request

COOKIE = "q90_session"
SESSION_SECONDS = 12 * 3600
_ph = PasswordHasher()  # Argon2id, library defaults (RFC 9106 low-memory profile)
_DUMMY = _ph.hash("not-a-real-password")


def is_production() -> bool:
    return os.environ.get("QUANT90_ENV", "development") == "production"


def _secret() -> str:
    s = os.environ.get("QUANT90_JWT_SECRET", "")
    if s:
        if len(s) < 32:
            raise RuntimeError("QUANT90_JWT_SECRET must be at least 32 characters")
        return s
    if is_production():
        raise RuntimeError("QUANT90_JWT_SECRET is required when QUANT90_ENV=production")
    global _EPHEMERAL
    try:
        return _EPHEMERAL
    except NameError:
        _EPHEMERAL = secrets.token_urlsafe(48)  # development only: sessions die with the process
        return _EPHEMERAL


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str | None) -> bool:
    try:
        return _ph.verify(hashed or _DUMMY, pw) and hashed is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_problem(pw: str, email: str) -> str | None:
    if len(pw) < 10:
        return "password must be at least 10 characters"
    if len(pw) > 128:
        return "password must be at most 128 characters"
    if pw.lower() in ("password123", "1234567890", "qwertyuiop") or pw.lower() == email.lower().split("@")[0]:
        return "password is too easy to guess"
    return None


def make_token(user_id: str, version: int) -> str:
    now = int(time.time())
    return jwt.encode({"sub": user_id, "ver": version, "iat": now, "exp": now + SESSION_SECONDS}, _secret(), algorithm="HS256")


def read_token(token: str) -> tuple[str, int] | None:
    try:
        d = jwt.decode(token, _secret(), algorithms=["HS256"], options={"require": ["exp", "sub"]})
        return d["sub"], int(d.get("ver", 0))
    except jwt.PyJWTError:
        return None


# ------------------------------------------------------------------------------ rate limiting
class RateLimiter:
    """Sliding-window limiter held in process memory. Adequate for a single instance; use a shared store
    (e.g. Redis) before running several instances behind a load balancer."""

    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str, limit: int, window: int) -> None:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(429, "too many requests", headers={"Retry-After": str(window)})
        q.append(now)

    def reset(self) -> None:
        self.hits.clear()


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    # Only trust X-Forwarded-For when explicitly told a proxy sets it.
    if os.environ.get("QUANT90_TRUST_PROXY") == "1":
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit(name: str, limit: int, window: int = 60):
    def dep(request: Request) -> None:
        limiter.check(f"{name}:{client_ip(request)}", limit, window)
    return dep
