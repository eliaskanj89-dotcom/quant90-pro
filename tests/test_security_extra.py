"""Extra security checks: injection-shaped input, restricted content in public responses, secrets in the bundle."""
import re
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from quant90.api import deps, security  # noqa: E402
from support_site import db, event, publish  # noqa: E402


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("QUANT90_DB_URL", f"sqlite:///{tmp_path}/s.sqlite")
    monkeypatch.setenv("QUANT90_JWT_SECRET", "x" * 40)
    monkeypatch.delenv("QUANT90_DEMO_MODE", raising=False)
    deps.reset_factory()
    security.limiter.reset()
    from quant90.api.app import create_app
    return create_app()


def test_injection_shaped_input_is_inert_and_vip_content_never_leaves_the_server(app):
    with db() as s:
        publish(s, event(s, 2, 0, "completed"), tier="vip", title="SECRET-VIP-TITLE")
        publish(s, event(s, 2, 0, "completed"), tier="free", title="<script>alert(1)</script>")
        s.commit()
    c = TestClient(app, base_url="http://testserver")
    for q in ("' OR 1=1 --", "%'; DROP TABLE published_pick; --", "<img src=x onerror=alert(1)>"):
        r = c.get("/api/picks", params={"q": q, "sport": q, "status": q, "tier": q})
        assert r.status_code == 200 and r.json()["picks"] == []
    body = c.get("/api/picks").text
    assert "SECRET-VIP-TITLE" not in body and c.get("/api/export.csv").text.count("SECRET-VIP-TITLE") == 0
    assert c.get("/api/tracker").status_code == 200 and "published_pick" in str(db().execute(__import__("sqlalchemy").text("select name from sqlite_master")).fetchall())
    assert c.get("/api/tracker?basis=x'; --").status_code == 422
    assert c.get("/api/admin/disputes").status_code in (401, 403) and c.get("/api/admin/review-queue").status_code in (401, 403)


def test_no_secrets_or_keys_in_the_frontend_bundle_or_source():
    root = Path(__file__).resolve().parents[1]
    pat = re.compile(r"(sk_(live|test)_[A-Za-z0-9]{10,}|whsec_[A-Za-z0-9]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN (RSA )?PRIVATE KEY)")
    files = list((root / "web" / "dist").rglob("*.js")) + list((root / "web" / "src").rglob("*.ts*")) + list((root / "src").rglob("*.py"))
    assert files
    assert [str(f) for f in files if pat.search(f.read_text(errors="ignore"))] == []
