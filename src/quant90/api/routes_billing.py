"""Subscription payments through Stripe Checkout, prepared for TEST MODE only.

Nothing here runs until the owner (1) sets payments_enabled in the admin settings, (2) provides
STRIPE_SECRET_KEY (a test key, sk_test_...), STRIPE_WEBHOOK_SECRET and (3) stores the Stripe price id on the
plan. Without those, every endpoint answers 503 'payments_not_activated'. Card data never touches this server.
Live keys (sk_live_...) are refused unless QUANT90_ALLOW_LIVE_PAYMENTS=1.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from quant90.api import security
from quant90.api.deps import csrf_guard, get_session, require_user
from quant90.api.settings import get_setting
from quant90.services.publishing import audit
from quant90.storage.commercial import AppUser, Plan, Subscription

router = APIRouter(prefix="/api/billing", tags=["billing"])


def _stripe():
    key = os.environ.get("STRIPE_SECRET_KEY", "")
    if not key:
        raise HTTPException(503, "payments_not_activated")
    if key.startswith("sk_live_") and os.environ.get("QUANT90_ALLOW_LIVE_PAYMENTS") != "1":
        raise HTTPException(503, "live payment keys are refused until live payments are explicitly approved")
    import stripe
    stripe.api_key = key
    return stripe


@router.post("/checkout", dependencies=[Depends(csrf_guard), Depends(security.rate_limit("checkout", 10, 60))])
def checkout(request: Request, user: AppUser = Depends(require_user), session: Session = Depends(get_session)):
    if not get_setting(session, "payments_enabled"):
        raise HTTPException(503, "payments_not_activated")
    plan = session.get(Plan, "vip")
    if plan is None or not plan.provider_price_id:
        raise HTTPException(503, "payments_not_activated")
    stripe = _stripe()
    base = os.environ.get("QUANT90_PUBLIC_URL", "http://localhost:8000").rstrip("/")
    cs = stripe.checkout.Session.create(mode="subscription", line_items=[{"price": plan.provider_price_id, "quantity": 1}],
                                        client_reference_id=user.id, customer_email=user.email,
                                        success_url=f"{base}/app/account?checkout=success",
                                        cancel_url=f"{base}/membership")
    audit(session, user.id, "billing.checkout_started", "app_user", user.id)
    session.commit()
    return {"url": cs.url}


def _apply(session: Session, user_id: str | None, customer: str | None, sub_id: str | None, status: str | None,
           period_end: int | None) -> bool:
    sub = None
    if user_id:
        sub = session.get(Subscription, user_id)
    if sub is None and customer:
        sub = session.query(Subscription).filter_by(provider_customer_id=customer).first()
    if sub is None:
        return False
    mapped = {"active": "active", "trialing": "trialing", "past_due": "past_due", "canceled": "canceled",
              "unpaid": "past_due", "incomplete_expired": "canceled"}.get(status or "", None)
    if mapped:
        sub.status = mapped
        sub.plan_code = "vip" if mapped in ("active", "trialing", "past_due") else sub.plan_code
    sub.provider, sub.updated_at = "stripe", datetime.now(timezone.utc)
    sub.provider_customer_id = customer or sub.provider_customer_id
    sub.provider_subscription_id = sub_id or sub.provider_subscription_id
    if period_end:
        sub.current_period_end = datetime.fromtimestamp(period_end, timezone.utc)
    audit(session, None, "billing.webhook_applied", "subscription", sub.user_id, {"status": mapped})
    return True


@router.post("/webhook")
async def webhook(request: Request, session: Session = Depends(get_session)):
    secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
    if not secret:
        raise HTTPException(503, "payments_not_activated")
    import stripe
    payload = await request.body()
    try:
        event = stripe.Webhook.construct_event(payload, request.headers.get("stripe-signature", ""), secret)
    except Exception:  # bad signature or payload: never process
        raise HTTPException(400, "invalid signature")
    event = event.to_dict() if hasattr(event, "to_dict") else event
    obj = event["data"]["object"]
    if event["type"] == "checkout.session.completed":
        _apply(session, obj.get("client_reference_id"), obj.get("customer"), obj.get("subscription"), "active", None)
    elif event["type"] in ("customer.subscription.updated", "customer.subscription.deleted"):
        _apply(session, None, obj.get("customer"), obj.get("id"),
               "canceled" if event["type"].endswith("deleted") else obj.get("status"), obj.get("current_period_end"))
    session.commit()
    return {"received": True}
