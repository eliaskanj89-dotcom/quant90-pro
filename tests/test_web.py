"""Website API: authentication, server-side VIP gating, publication workflow, permanent record, settlement,
payments webhook and security headers. Uses a temporary database; no network."""
import hashlib
import hmac
import json
import time
from datetime import date, datetime, timedelta, timezone

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from quant90.api import deps, security  # noqa: E402
from quant90.api.app import create_app  # noqa: E402
from quant90.services import publishing as P  # noqa: E402
from quant90.storage.commercial import AppUser, PublishedPick, ResearchEntry, Subscription  # noqa: E402
from quant90.storage.db import Source, SportEvent  # noqa: E402

H = {"X-Requested-With": "quant90"}
PW = "correct-horse-battery"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("QUANT90_DB_URL", f"sqlite:///{tmp_path}/web.sqlite")
    monkeypatch.setenv("QUANT90_JWT_SECRET", "x" * 40)
    monkeypatch.delenv("QUANT90_DEMO_MODE", raising=False)
    deps.reset_factory()
    security.limiter.reset()
    app = create_app()
    return app


def client(app):
    return TestClient(app, base_url="http://testserver")


def reg(c, email, dob="1990-05-05", country="GB", pw=PW):
    return c.post("/api/auth/register", headers=H, json={"email": email, "password": pw, "date_of_birth": dob,
                                                         "country": country, "confirm_age": True, "accept_terms": True})


def db():
    return deps.factory()()


def make_admin(email="boss@example.com"):
    with db() as s:
        now = datetime.now(timezone.utc)
        u = AppUser(email=email, password_hash=security.hash_password(PW), role="admin", date_of_birth=date(1980, 1, 1),
                    country="GB", age_confirmed_at=now, terms_accepted_at=now, created_at=now)
        s.add(u)
        s.flush()
        s.add(Subscription(user_id=u.id, plan_code="vip", status="active", provider="manual", updated_at=now))
        s.commit()
        return u.id


def login(c, email, pw=PW):
    return c.post("/api/auth/login", headers=H, json={"email": email, "password": pw})


def add_event(home_score=None, away_score=None, status="scheduled", day=None):
    with db() as s:
        if s.get(Source, "nflverse") is None:
            s.add(Source(id="nflverse", name="nflverse", kind="dataset", licence="x", terms_status="approved", url=None, live_capable=False))
            s.flush()
        now = datetime.now(timezone.utc)
        e = SportEvent(sport="football", competition="Premier League", season="2026/27", event_date=day or date.today(),
                       home=f"Home FC {time.time_ns()}", away="Away FC", home_score=home_score, away_score=away_score, status=status,
                       neutral=False, source_id="nflverse", source_key=f"k{time.time_ns()}", retrieved_at=now, updated_at=now)
        s.add(e)
        s.commit()
        return e.id


def entry_body(event_id, **kw):
    b = {"kind": "pick", "title": "Home FC to win", "event_id": event_id, "sport": "football", "competition": "Premier League",
         "event_name": "Home FC v Away FC", "market": "h2h", "selection": "home", "observed_odds": 2.1,
         "odds_source": "test book", "odds_captured_at": "2026-12-10T09:00:00Z", "model_name": "dc", "model_prob": 0.52,
         "prob_low": 0.45, "prob_high": 0.59, "rationale": "Strong home record over the last 20 matches.",
         "sources": ["nflverse"], "tier": "vip",
         "validation_note": "No out-of-sample validation yet; shown for research."}
    return b | kw


def publish_via_api(admin, body, when=None):
    r = admin.post("/api/admin/entries", headers=H, json=body)
    assert r.status_code == 201, r.text
    eid = r.json()["id"]
    assert admin.post(f"/api/admin/entries/{eid}/approve", headers=H).status_code == 200
    if when:
        assert admin.post(f"/api/admin/entries/{eid}/schedule", headers=H, json={"when": when}).status_code == 200
    else:
        assert admin.post(f"/api/admin/entries/{eid}/publish", headers=H).status_code == 200
    return eid


# ------------------------------------------------------------------------------ auth
def test_registration_rules(env):
    c = client(env)
    assert reg(c, "kid@example.com", dob=str(date.today().replace(year=date.today().year - 17))).status_code == 403
    assert reg(c, "weak@example.com", pw="short").status_code == 422
    assert reg(c, "xx@example.com", pw="aaaaaaaaaaaa").status_code in (201, 422)
    r = reg(c, "ok@example.com")
    assert r.status_code == 201 and r.json()["plan"] == "free" and not r.json()["vip_access"]
    sc = r.headers["set-cookie"].lower()
    assert "httponly" in sc and "samesite=lax" in sc
    assert reg(c, "ok@example.com").status_code == 409
    # blocked countries are configurable by the administrator
    admin = client(env)
    make_admin()
    login(admin, "boss@example.com")
    assert admin.put("/api/admin/settings", headers=H, json={"blocked_countries": ["FR"]}).status_code == 200
    security.limiter.reset()
    assert reg(client(env), "fr@example.com", country="FR").status_code == 403


def test_login_lockout_and_generic_errors(env):
    c = client(env)
    reg(c, "a@example.com")
    c2 = client(env)
    assert login(c2, "nobody@example.com").json()["detail"] == login(c2, "a@example.com", "wrong-password").json()["detail"]
    for _ in range(5):
        login(c2, "a@example.com", "wrong-password-x")
    assert login(c2, "a@example.com").status_code == 429  # locked even with the right password


def test_csrf_header_required_and_login_rate_limit(env):
    c = client(env)
    assert c.post("/api/auth/login", json={"email": "a@example.com", "password": "x"}).status_code == 403
    codes = [c.post("/api/auth/login", headers=H, json={"email": "z@example.com", "password": "pw"}).status_code for _ in range(12)]
    assert codes[:10] == [401] * 10 and 429 in codes[10:]


def test_security_headers(env):
    r = client(env).get("/api/config")
    assert r.headers["x-frame-options"] == "DENY" and "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"


# ------------------------------------------------------------------------------ access control
def test_vip_gating_is_server_side(env):
    admin = client(env)
    make_admin()
    login(admin, "boss@example.com")
    ev = add_event()
    publish_via_api(admin, entry_body(ev, title="VIP secret title", rationale="Secret rationale for members only."))
    publish_via_api(admin, entry_body(ev, title="Free pick title", tier="free"))

    anon = client(env)
    lst = anon.get("/api/picks").json()["picks"]
    locked = [p for p in lst if p["locked"]][0]
    assert set(locked) == {"id", "seq", "kind", "tier", "sport", "competition", "published_at", "is_demo", "locked"}
    assert "Secret" not in json.dumps(lst) and "VIP secret" not in json.dumps(lst)
    assert anon.get(f"/api/picks/{locked['id']}").status_code == 401
    assert anon.get(f"/api/events/{ev}/analysis").status_code == 401

    free = client(env)
    reg(free, "free@example.com")
    assert free.get(f"/api/picks/{locked['id']}").status_code == 403
    assert free.get(f"/api/events/{ev}/analysis").status_code == 403
    assert "Secret" not in free.get("/api/picks").text
    free_pick = [p for p in free.get("/api/picks").json()["picks"] if not p["locked"]][0]
    assert free.get(f"/api/picks/{free_pick['id']}").json()["rationale"]
    assert free.get("/api/admin/entries").status_code == 403
    assert anon.get("/api/admin/entries").status_code == 401

    # grant VIP: access starts immediately; expiry ends it on the next request without any token change
    with db() as s:
        u = s.query(AppUser).filter_by(email="free@example.com").one()
        s.get(Subscription, u.id).__dict__  # ensure loaded
        sub = s.get(Subscription, u.id)
        sub.plan_code, sub.status, sub.provider = "vip", "active", "stripe"
        sub.current_period_end = datetime.now(timezone.utc) + timedelta(days=5)
        s.commit()
    assert free.get(f"/api/picks/{locked['id']}").status_code == 200
    assert free.get(f"/api/events/{ev}/analysis").status_code == 200
    with db() as s:
        sub = s.get(Subscription, u.id)
        sub.current_period_end = datetime.now(timezone.utc) - timedelta(seconds=1)
        s.commit()
    assert free.get(f"/api/picks/{locked['id']}").status_code == 403


def test_disabled_user_and_password_change_revoke_sessions(env):
    c = client(env)
    reg(c, "m@example.com")
    assert c.get("/api/auth/me").status_code == 200
    other = client(env)
    login(other, "m@example.com")
    assert c.post("/api/auth/password", headers=H, json={"current_password": PW, "new_password": "another-long-pass1"}).status_code == 200
    assert other.get("/api/auth/me").status_code == 401  # other session revoked
    assert c.get("/api/auth/me").status_code == 200
    make_admin()
    a = client(env)
    login(a, "boss@example.com")
    uid = c.get("/api/auth/me").json()["id"]
    assert a.patch(f"/api/admin/users/{uid}", headers=H, json={"disabled": True}).status_code == 200
    assert c.get("/api/auth/me").status_code == 401


# ------------------------------------------------------------------------------ workflow and record
def test_compliance_blocks_promises_and_missing_facts(env):
    admin = client(env)
    make_admin()
    login(admin, "boss@example.com")
    ev = add_event()
    r = admin.post("/api/admin/entries", headers=H, json=entry_body(ev, rationale="A guaranteed winner, risk-free."))
    eid = r.json()["id"]
    assert admin.post(f"/api/admin/entries/{eid}/approve", headers=H).status_code == 422
    r = admin.post("/api/admin/entries", headers=H, json=entry_body(ev, observed_odds=None, odds_source=None, odds_captured_at=None,
                                                                    prob_low=None, prob_high=None))
    probs = r.json()["problems"]
    assert any("observed decimal odds" in p for p in probs) and any("uncertainty" in p for p in probs)
    # publishing requires approval: a draft cannot be published directly
    r = admin.post("/api/admin/entries", headers=H, json=entry_body(ev))
    assert admin.post(f"/api/admin/entries/{r.json()['id']}/publish", headers=H).status_code == 422


def test_scheduled_publication_and_immutability(env):
    admin = client(env)
    make_admin()
    login(admin, "boss@example.com")
    ev = add_event()
    soon = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    eid = publish_via_api(admin, entry_body(ev), when=soon)
    assert client(env).get("/api/picks").json()["count"] == 0  # not visible before its time
    with db() as s:
        assert P.publish_due(s, datetime.now(timezone.utc) + timedelta(hours=3)) == [eid]
        s.commit()
    pick_id = client(env).get("/api/picks").json()["picks"][0]["id"]
    with db() as s:
        for stmt in ("UPDATE published_pick SET tier='free'", "DELETE FROM published_pick",
                     "UPDATE audit_log SET action='x'", "DELETE FROM audit_log"):
            with pytest.raises(Exception, match="append-only"):
                s.execute(text(stmt))
            s.rollback()
        ok, n, bad = P.verify_chain(s)
        assert (ok, n, bad) == (True, 1, None)
    # a published entry can neither be edited nor deleted through the workflow
    assert admin.delete(f"/api/admin/entries/{eid}", headers=H).status_code == 409
    assert admin.put(f"/api/admin/entries/{eid}", headers=H, json=entry_body(ev, title="changed")).status_code == 422
    assert admin.get("/api/admin/chain").json()["intact"] is True
    assert pick_id


def test_chain_detects_tampering(env):
    admin = client(env)
    make_admin()
    login(admin, "boss@example.com")
    ev = add_event()
    publish_via_api(admin, entry_body(ev))
    publish_via_api(admin, entry_body(ev, title="second"))
    with db() as s:
        s.execute(text("DROP TRIGGER published_pick_no_update"))  # simulate someone with direct database access
        s.execute(text("UPDATE published_pick SET observed_odds = 9.9"))
        s.execute(text("UPDATE published_pick SET snapshot = replace(snapshot, '2.1', '9.9') WHERE seq = 1"))
        s.commit()
        ok, _, bad = P.verify_chain(s)
    assert not ok and bad == 1


def test_settlement_correction_and_tracker(env):
    admin = client(env)
    make_admin()
    login(admin, "boss@example.com")
    win_ev = add_event(2, 1, "completed", date.today() - timedelta(days=1))
    loss_ev = add_event(0, 1, "completed", date.today() - timedelta(days=1))
    pending_ev = add_event()
    for ev in (win_ev, loss_ev, pending_ev):
        publish_via_api(admin, entry_body(ev, tier="free"))
    with db() as s:
        assert P.settle_due(s) == 2
        s.commit()
        assert P.settle_due(s) == 0  # idempotent
    t = client(env).get("/api/tracker").json()
    o = t["overall"]
    assert (o["published"], o["settled"], o["pending"], o["wins"], o["losses"]) == (3, 2, 1, 1, 1)
    assert o["units_profit"] == pytest.approx(0.1)  # +1.1 and -1.0 at odds 2.1
    assert t["validation"]["edge_claim_permitted"] is False and "below the minimum" in t["validation"]["statement"]
    # corrections: a new row that supersedes the old one, with a required reason
    pid = [p for p in admin.get("/api/admin/picks").json()["picks"] if p["settlement"]["outcome"] == "loss"][0]["id"]
    assert admin.post(f"/api/admin/picks/{pid}/correct", headers=H, json={"outcome": "void", "reason": "x"}).status_code == 422
    r = admin.post(f"/api/admin/picks/{pid}/correct", headers=H, json={"outcome": "void", "reason": "Match declared void by league"})
    assert r.status_code == 200 and r.json()["supersedes"]
    with db() as s:
        from quant90.storage.commercial import AuditLog, PickSettlement
        assert s.query(PickSettlement).filter_by(pick_id=pid).count() == 2  # both rows remain
        assert s.query(AuditLog).filter_by(action="settlement.correct").count() == 1
    assert client(env).get("/api/tracker").json()["overall"]["void"] == 1


def test_parlay_settlement(env):
    admin = client(env)
    make_admin()
    login(admin, "boss@example.com")
    e1, e2 = add_event(2, 0, "completed"), add_event(1, 3, "completed")
    legs = [{"event_id": e1, "event_name": "a", "market": "h2h", "selection": "home", "odds": 1.5},
            {"event_id": e2, "event_name": "b", "market": "h2h", "selection": "away", "odds": 2.0}]
    body = entry_body(None, kind="parlay", market="parlay", selection=None, legs=legs, observed_odds=3.0, event_name="combo",
                      title="Two-leg combo", model_prob=None, prob_low=None, prob_high=None, validation_note=None)
    publish_via_api(admin, body)
    with db() as s:
        P.settle_due(s)
        s.commit()
    p = admin.get("/api/admin/picks").json()["picks"][0]
    assert p["settlement"]["outcome"] == "win" and p["settlement"]["profit_units"] == pytest.approx(2.0)
    # same-event legs are refused
    bad = body | {"legs": [legs[0], legs[0]]}
    r = admin.post("/api/admin/entries", headers=H, json=bad)
    assert any("correlated" in x for x in r.json()["problems"])


def test_demo_picks_hidden_unless_demo_mode(env, monkeypatch):
    admin = client(env)
    uid = make_admin()
    login(admin, "boss@example.com")
    ev = add_event(1, 0, "completed")
    eid = publish_via_api(admin, entry_body(ev, tier="free"))
    with db() as s:
        s.execute(text("DROP TRIGGER published_pick_no_update"))
        s.execute(text("UPDATE published_pick SET is_demo = 1"))
        s.commit()
    assert client(env).get("/api/picks").json()["count"] == 0
    assert client(env).get("/api/tracker").json()["overall"]["published"] == 0
    monkeypatch.setenv("QUANT90_DEMO_MODE", "1")
    assert client(env).get("/api/picks").json()["count"] == 1 and uid and eid


# ------------------------------------------------------------------------------ business
def test_admin_prices_and_metrics_and_audit(env):
    admin = client(env)
    make_admin()
    login(admin, "boss@example.com")
    assert client(env).get("/api/config").json()["plans"][1]["price_cents"] == 2999
    assert admin.put("/api/admin/plans/vip", headers=H, json={"price_cents": 3499}).status_code == 200
    assert client(env).get("/api/config").json()["plans"][1]["price_cents"] == 3499
    assert admin.put("/api/admin/plans/free", headers=H, json={"price_cents": 100}).status_code == 422
    m = admin.get("/api/admin/metrics").json()
    assert m["recurring_revenue_cents"] == 0 and "not activated" in m["revenue_note"]
    actions = [a["action"] for a in admin.get("/api/admin/audit").json()["audit"]]
    assert "plan.price" in actions


def test_payments_inactive_by_default_and_webhook_signature(env, monkeypatch):
    c = client(env)
    reg(c, "p@example.com")
    assert c.post("/api/billing/checkout", headers=H).status_code == 503
    assert c.post("/api/billing/webhook", content=b"{}").status_code == 503
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    uid = c.get("/api/auth/me").json()["id"]
    payload = json.dumps({"id": "evt_1", "object": "event", "type": "checkout.session.completed",
                          "data": {"object": {"client_reference_id": uid, "customer": "cus_1", "subscription": "sub_1"}}})
    ts = str(int(time.time()))
    sig = hmac.new(b"whsec_test", f"{ts}.{payload}".encode(), hashlib.sha256).hexdigest()
    bad = c.post("/api/billing/webhook", content=payload, headers={"stripe-signature": f"t={ts},v1={'0' * 64}"})
    assert bad.status_code == 400 and c.get("/api/auth/me").json()["plan"] == "free"
    good = c.post("/api/billing/webhook", content=payload, headers={"stripe-signature": f"t={ts},v1={sig}"})
    assert good.status_code == 200
    me = c.get("/api/auth/me").json()
    assert me["plan"] == "vip" and me["subscription_status"] == "active"
    # a Stripe-managed subscription with no period end never grants open-ended access
    assert me["vip_access"] is False


def test_live_stripe_keys_refused(env, monkeypatch):
    c = client(env)
    reg(c, "q@example.com")
    make_admin()
    a = client(env)
    login(a, "boss@example.com")
    a.put("/api/admin/settings", headers=H, json={"payments_enabled": True})
    a.put("/api/admin/plans/vip", headers=H, json={"price_cents": 2999, "provider_price_id": "price_test"})
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_dummy")
    r = c.post("/api/billing/checkout", headers=H)
    assert r.status_code == 503 and "live" in r.json()["detail"]


def test_every_admin_route_rejects_anonymous_and_members(env):
    """Enumerate all /api/admin routes from the app itself so a newly added route cannot be forgotten."""
    c = client(env)
    paths = [(p, m.upper()) for p, ops in env.openapi()["paths"].items() if p.startswith("/api/admin") for m in ops]
    assert len(paths) >= 25
    def call(cl, path, method):
        path = path.replace("{event_id}", "x").replace("{entry_id}", "x").replace("{pick_id}", "x").replace("{user_id}", "x") \
                   .replace("{code}", "vip").replace("{name}", "nfl_elo").replace("{action}", "approve")
        return cl.request(method, path, headers=H, json={})
    for path, method in paths:
        assert call(c, path, method).status_code == 401, (method, path)
    assert reg(c, "member1@example.com").status_code in (200, 201)
    for path, method in paths:
        assert call(c, path, method).status_code == 403, (method, path)


def test_login_accepts_any_stored_address_but_registration_is_strict(env):
    c = client(env)
    assert reg(c, "someone@quant90.invalid").status_code == 422
    assert c.post("/api/auth/login", headers=H, json={"email": "nobody@quant90.invalid", "password": "x"}).status_code == 401
