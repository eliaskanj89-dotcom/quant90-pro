"""Site settings (stored in app_setting) and plan seeding. Defaults are deliberately conservative."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from quant90.storage.commercial import AppSetting, Plan

DEFAULTS = {
    "min_age": 18,                  # raise to 21 where required; legal review pending
    "blocked_countries": [],        # ISO alpha-2 codes where registration is refused; to be set after legal review
    "payments_enabled": False,      # must stay false until the owner approves payments
    "registration_open": True,
    "paid_content_enabled": False,  # VIP picks are only sold when the owner confirms the legal review is complete
    "site_name": "QUANT90",
}
PLANS = [("free", "Free", 0), ("vip", "VIP", 2999)]
HELPLINE_NOTE = ("If gambling is causing you harm, free confidential support is available. "
                 "In the US call 1-800-GAMBLER; in the UK call the National Gambling Helpline on 0808 8020 133; "
                 "elsewhere search for your national helpline.")


def get_setting(session: Session, key: str):
    row = session.get(AppSetting, key)
    return row.value if row else DEFAULTS[key]


def set_setting(session: Session, key: str, value) -> None:
    if key not in DEFAULTS:
        raise KeyError(key)
    row = session.get(AppSetting, key)
    now = datetime.now(timezone.utc)
    if row is None:
        session.add(AppSetting(key=key, value=value, updated_at=now))
    else:
        row.value, row.updated_at = value, now


def seed_plans(session: Session) -> None:
    now = datetime.now(timezone.utc)
    for code, name, cents in PLANS:
        if session.get(Plan, code) is None:
            session.add(Plan(code=code, name=name, price_cents=cents, currency="USD", interval="month", updated_at=now))
    session.flush()
