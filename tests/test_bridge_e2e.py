"""End-to-end lifecycle through the bridge, against a Node test double that runs the REAL Base44 ledger/bridge code.

This proves the protocol and cross-language accounting. It does NOT prove the deployed Base44 app (hosting, secrets, entities);
that needs a private deployment the founder has not yet approved."""
import json
import os
import shutil
import subprocess
import urllib.request
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, select

from quant90.bridge import backup as B
from quant90.bridge.client import BridgeClient, BridgeError, sign
from quant90.bridge.sync import run_sync
from quant90.storage.commercial import BridgeAck, PickSettlement, PublishedPick, ResearchEntry
from support_site import admin, db, event

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
SECRET = "test-secret-not-real"
ROOT = Path(__file__).parent


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    from quant90.api import deps
    pg = os.environ.get("Q90_TEST_PG")      # optional: run the same tests on a real PostgreSQL (fresh schema each test)
    if pg:
        from sqlalchemy import create_engine, text
        with create_engine(pg).begin() as c:
            c.execute(text("DROP SCHEMA public CASCADE"))
            c.execute(text("CREATE SCHEMA public"))
    monkeypatch.setenv("QUANT90_DB_URL", pg or f"sqlite:///{tmp_path}/e.sqlite")
    monkeypatch.setenv("QUANT90_JWT_SECRET", "x" * 40)
    deps.reset_factory()
    yield
    deps.reset_factory()


@pytest.fixture()
def server():
    env = {**os.environ, "FAKE_BRIDGE_SECRET": SECRET, "PORT": "0"}
    p = subprocess.Popen(["node", str(ROOT / "e2e/fake_base44_server.mjs")], stdout=subprocess.PIPE, text=True, env=env)
    line = p.stdout.readline().strip()
    assert line.startswith("READY"), line
    base = f"http://127.0.0.1:{line.split()[1]}"
    yield base
    p.terminate()
    p.wait(timeout=5)


def post(base, path, obj):
    r = urllib.request.Request(base + path, data=json.dumps(obj).encode(), method="POST")
    return json.loads(urllib.request.urlopen(r, timeout=10).read())


def state(base):
    return json.loads(urllib.request.urlopen(base + "/_state", timeout=10).read())["store"]


def client(base, **kw):
    return BridgeClient(base + "/bridge", SECRET, sleep=lambda s: None, **kw)


def entry(s, ev, **kw):
    a = admin(s)
    now = datetime.now(timezone.utc)
    f = dict(kind="pick", title="TEST PUBLICATION (historical event)", event_id=ev.id if ev else None, sport="football", competition="Premier League",
             event_name="Home v Away", market="h2h", selection="home", units=1.0, observed_odds=2.0, odds_source="test fixture",
             odds_captured_at=now, tier="free", status="in_review", created_by=a.id, created_at=now, updated_at=now,
             rationale="", sources=[], is_demo=True)
    f.update(kw)
    e = ResearchEntry(**f)
    s.add(e)
    s.flush()
    return e


def test_full_lifecycle_and_idempotency(server, tmp_path):
    s = db()
    past = date.today() - timedelta(days=30)
    win = event(s, 2, 1, "completed", past)
    loss = event(s, 0, 1, "completed", past)
    half = event(s, 2, 1, "completed", past)   # total 3 goals, over 2.75 -> half win
    push = event(s, 1, 1, "completed", past)   # total 2, over 2.0 -> push
    pend = event(s, None, None, "scheduled", date.today() + timedelta(days=3))
    e_win = entry(s, win, observed_odds=2.5, units=2.0)
    e_loss = entry(s, loss, observed_odds=1.8)
    e_half = entry(s, half, market="total", selection="over", line=2.75, observed_odds=1.9)
    e_push = entry(s, push, market="total", selection="over", line=2.0, observed_odds=1.9)
    e_pend = entry(s, pend)
    legs = [{"event_id": win.id, "event_name": "A", "market": "h2h", "selection": "home", "odds": 2.0},
            {"event_id": loss.id, "event_name": "B", "market": "h2h", "selection": "home", "odds": 1.5}]
    e_par = entry(s, None, kind="parlay", market="parlay", selection="", event_name="Parlay", legs=legs, observed_odds=3.0)
    legs2 = [legs[0], {**legs[1], "selection": "away"}]
    e_par2 = entry(s, None, kind="parlay", market="parlay", selection="", event_name="Parlay won", legs=legs2, observed_odds=3.0)
    s.commit()
    c = client(server)

    # 1. push for review: nothing is published without an admin decision
    r = run_sync(s, c)
    assert r["result"]["push_research"]["sent"] == 7
    pk = state(server)["Pick"]
    assert len(pk) == 7 and {p["status"] for p in pk} == {"under_review"}
    assert s.scalar(select(func.count()).select_from(PublishedPick)) == 0
    assert run_sync(s, c)["result"]["push_research"]["sent"] == 7          # re-sent: updates, never duplicates
    assert len(state(server)["Pick"]) == 7

    # 2. admin approves and schedules (simulated website action), one record is rejected
    past_t = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    for e in (e_win, e_loss, e_half, e_push, e_par, e_par2):
        post(server, "/_decide", {"research_ref": e.id, "status": "scheduled", "publish_at": past_t, "reviewed_by": "founder"})
    post(server, "/_decide", {"research_ref": e_pend.id, "status": "rejected", "review_note": "not needed"})

    # 3. no site visit: the scheduled job pulls decisions, releases, marks, settles and pushes
    r = run_sync(s, c)
    assert r["status"] == "success", r
    assert r["result"]["release"]["released"] == 6
    pubs = {p["research_ref"]: p for p in state(server)["Pick"]}
    assert all(pubs[e.id]["status"] == "published" and pubs[e.id]["ledger_hash"] for e in (e_win, e_loss, e_half, e_push, e_par, e_par2))
    assert pubs[e_pend.id]["status"] == "rejected"
    assert s.get(ResearchEntry, e_pend.id).status == "rejected"
    assert s.scalar(select(func.count()).select_from(PublishedPick)) == 6
    st = r["result"]["settlements"]
    assert st["booked"] == 6 and not st["mismatch"] and not st["review"] and not st["errors"], st

    # 4. units and ROI computed by the website ledger match hand calculation
    by = {x["pick_id"]: x for x in state(server)["Settlement"]}
    idof = {p["research_ref"]: p["id"] for p in state(server)["Pick"]}
    got = {k: (by[idof[k]]["result"], by[idof[k]]["pnl_units"]) for k in (e_win.id, e_loss.id, e_half.id, e_push.id, e_par.id, e_par2.id)}
    assert got[e_win.id] == ("won", "3.0000")                 # 2u * (2.5-1)
    assert got[e_loss.id] == ("lost", "-1.0000")
    assert got[e_half.id] == ("half_won", "0.4500")           # 1 * 0.9 / 2
    assert got[e_push.id] == ("push", "0.0000")
    assert got[e_par.id][0] == "lost" and got[e_par.id][1] == "-1.0000"   # one lost leg loses the parlay
    assert got[e_par2.id] == ("won", "2.0000")                # 2.0 * 1.5 = 3.0 odds
    summ = json.loads(urllib.request.urlopen(server + "/_summary").read())
    assert summ["settled"] == 6 and Decimal(summ["netUnits"]) == Decimal("3.45")
    # every settlement carries provider evidence
    assert all(x["provider"] and x["retrieved_at"] and x["evidence"] for x in state(server)["Settlement"])
    assert all(x["reconciliation"] in ("match", "not_checked") for x in state(server)["Settlement"])

    # 5. repeated processing creates nothing new
    before = (len(state(server)["Settlement"]), len(state(server)["AuditLog"]), s.scalar(select(func.count()).select_from(PickSettlement)))
    for _ in range(3):
        r = run_sync(s, c)
        assert r["result"]["release"]["released"] == 0 and r["result"]["settlements"]["sent"] == 0
    assert before == (len(state(server)["Settlement"]), len(state(server)["AuditLog"]), s.scalar(select(func.count()).select_from(PickSettlement)))
    # even if the engine's acknowledgements are lost, the website refuses to book twice
    s.query(BridgeAck).filter_by(kind="settled").delete()
    s.commit()
    r = run_sync(s, c)
    assert r["result"]["settlements"]["booked"] == 0 and r["result"]["settlements"]["duplicate"] == 6
    assert len(state(server)["Settlement"]) == 6
    # heartbeats reached the job table
    assert any(j["job"] == "bridge-sync" and j["status"] == "success" for j in state(server)["JobRun"])

    # 6. backup export, verification and isolated restore
    exp = B.export_all(c, include_members=False)
    v = B.verify_export(exp)
    assert v["ok"], v
    assert v["picks"] == 7 and v["settlements"] == 6 and Decimal(v["net_units_real"]) == 0   # all test records are demo: kept out of real performance
    info = B.restore_to_sqlite(exp, str(tmp_path / "restore-test.sqlite"))
    assert info["settlements_restored"] == 6
    # a tampered export must fail verification
    bad = json.loads(json.dumps(exp))
    bad["entities"]["Settlement"][0]["pnl_units"] = "99.0000"
    assert not B.verify_export(bad)["ok"]
    # full backup run writes a status file the health report reads
    note = B.run_backup(c, str(tmp_path / "bk"))
    assert note["check"]["ok"]


def test_pending_event_is_not_settled_and_postponed(server):
    s = db()
    pend = event(s, None, None, "scheduled", date.today() + timedelta(days=2))
    post_ = event(s, None, None, "postponed", date.today() - timedelta(days=1))
    a = entry(s, pend)
    b = entry(s, post_)
    s.commit()
    c = client(server)
    run_sync(s, c)
    for e in (a, b):
        post(server, "/_decide", {"research_ref": e.id, "status": "scheduled", "publish_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()})
    r = run_sync(s, c)
    assert r["result"]["release"]["released"] == 2
    assert r["result"]["settlements"]["sent"] == 0       # no result, so no settlement: nothing is invented
    assert state(server).get("Settlement", []) == []


def test_bad_signature_replay_and_outage(server):
    c = client(server)
    bad = BridgeClient(server + "/bridge", "wrong", retries=2, sleep=lambda s: None)
    with pytest.raises(BridgeError, match="401"):
        bad.call("health", payload={})
    assert bad.requests == 1                                  # a 401 is never retried
    body = json.dumps({"action": "health", "payload": {}}, separators=(",", ":"))
    old = str(int(datetime.now(timezone.utc).timestamp()) - 3600)
    req = urllib.request.Request(server + "/bridge", data=body.encode(), method="POST", headers={"x-q90-timestamp": old, "x-q90-signature": sign(SECRET, old, body)})
    with pytest.raises(urllib.error.HTTPError) as ei:
        urllib.request.urlopen(req)
    assert ei.value.code == 401                               # stale timestamp (replay window) rejected
    post(server, "/_fault", {"n": 2, "code": 503})
    assert c.call("health", payload={"ok": 1}) == {"ok": True}
    assert c.requests == 3                                    # two outages retried, then success
    post(server, "/_fault", {"n": 99, "code": 503})
    with pytest.raises(BridgeError, match="gave up"):
        c.call("health", payload={})


def test_provider_outage_in_sync_is_reported_not_hidden(server):
    s = db()
    ev = event(s, 2, 1, "completed", date.today() - timedelta(days=5))
    e = entry(s, ev)
    s.commit()
    post(server, "/_fault", {"n": 999, "code": 503})
    r = run_sync(s, client(server, retries=2))
    assert r["status"] in ("partial", "failed") and len(r["errors"]) >= 2
    assert "error" in r["result"]["push_research"] and "error" in r["result"]["pull_decisions"]
    assert s.get(ResearchEntry, e.id).status == "in_review"   # nothing changed while the website was unreachable
    post(server, "/_fault", {"n": 0, "code": 503})
    assert run_sync(s, client(server))["result"]["push_research"]["sent"] == 1   # recovers by itself on the next run


def test_engine_blocks_unsafe_decision(server):
    s = db()
    ev = event(s, 2, 1, "completed", date.today() - timedelta(days=5))
    e = entry(s, ev)
    s.commit()
    c = client(server)
    run_sync(s, c)
    e.units = 0     # the engine record became non-compliant after it was sent for review
    s.commit()
    post(server, "/_decide", {"research_ref": e.id, "status": "approved", "reviewed_by": "founder"})
    r = run_sync(s, c)
    assert s.get(ResearchEntry, e.id).status != "published"
    assert r["result"]["pull_decisions"]["blocked"] or r["result"]["push_research"].get("errors")


def test_encrypted_backup_includes_members_and_decrypts(server, tmp_path, monkeypatch):
    from cryptography.fernet import Fernet
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("BACKUP_KEY", key)
    c = client(server)
    c.call("heartbeat", job="x", status="success")
    note = B.run_backup(c, str(tmp_path / "bk"))
    assert note["encrypted"] and note["membership_included"] and note["verified"]
    raw = (tmp_path / "bk" / note["file"]).read_bytes()
    assert b"entities" not in raw                              # ciphertext, not readable JSON
    data = json.loads(Fernet(key.encode()).decrypt(raw))
    assert "Membership" in data["entities"]
    with pytest.raises(Exception):
        Fernet(Fernet.generate_key()).decrypt(raw)             # a wrong key cannot read it
