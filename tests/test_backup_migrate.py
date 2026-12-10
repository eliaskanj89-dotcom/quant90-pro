"""Backups: consistent copy, manifest, verification, tamper detection, restore without overwrite, recovery test,
and versioned migrations upgrading an old database."""
import sqlite3
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from sqlalchemy import create_engine, inspect, text  # noqa: E402

from quant90.api import deps, security  # noqa: E402
from quant90.storage import backup as B  # noqa: E402
from quant90.storage.db import init_db  # noqa: E402
from quant90.storage.migrate import MIGRATIONS, migrate  # noqa: E402
from support_site import db, event, publish  # noqa: E402


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("QUANT90_DB_URL", f"sqlite:///{tmp_path}/b.sqlite")
    monkeypatch.setenv("QUANT90_JWT_SECRET", "x" * 40)
    deps.reset_factory()
    security.limiter.reset()
    from quant90.api.app import create_app
    create_app()
    return tmp_path


def seed():
    from quant90.services import publishing as P
    with db() as s:
        publish(s, event(s, 2, 0, "completed"))
        publish(s, event(s, 0, 1, "completed"))
        P.settle_due(s)
        s.commit()


def test_backup_verify_restore_and_recovery(env):
    seed()
    src = env / "b.sqlite"
    b = B.make_backup(src, env / "bk")
    v = B.verify_backup(b)
    assert v["ok"] and v["manifest"]["counts"]["published_pick"] == 2 and v["manifest"]["chain_head"]
    out = B.restore_backup(b, env / "restored.sqlite")
    assert sqlite3.connect(out).execute("select count(*) from published_pick").fetchone()[0] == 2
    with pytest.raises(FileExistsError):
        B.restore_backup(b, out)
    assert B.recovery_test(src, env / "bk")["ok"]


def test_tampered_backup_is_rejected(env):
    seed()
    b = B.make_backup(env / "b.sqlite", env / "bk")
    with open(b, "r+b") as f:
        f.seek(4096)
        f.write(b"\x00\x01tamper")
    v = B.verify_backup(b)
    assert not v["ok"] and v["checks"]["sha256_matches"] is False
    with pytest.raises(ValueError):
        B.restore_backup(b, env / "nope.sqlite")


def test_migrations_upgrade_an_old_database_and_are_idempotent(tmp_path):
    url = f"sqlite:///{tmp_path}/old.sqlite"
    e = create_engine(url)
    init_db(e)
    with e.begin() as c:   # simulate the first release: no units / model_version columns, no migration log
        c.execute(text("DROP TABLE schema_migration"))
        c.execute(text("DROP INDEX uq_auto_settlement"))
        c.execute(text("ALTER TABLE research_entry DROP COLUMN units"))
        c.execute(text("ALTER TABLE research_entry DROP COLUMN model_version"))
    assert "units" not in {c["name"] for c in inspect(e).get_columns("research_entry")}
    assert migrate(e) == [m for m, _ in MIGRATIONS]
    assert {"units", "model_version"} <= {c["name"] for c in inspect(e).get_columns("research_entry")}
    assert migrate(e) == []
