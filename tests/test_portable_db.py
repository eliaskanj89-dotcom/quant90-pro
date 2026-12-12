"""Migration, persistence, backup and restore of the engine database (SQLite always; PostgreSQL when Q90_TEST_PG is set)."""
import os
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, text, update
from sqlalchemy.exc import DBAPIError

from quant90.api import deps
from quant90.services import publishing as P
from quant90.storage import portable as X
from quant90.storage.commercial import PickSettlement, PublishedPick
from quant90.storage.db import get_engine
from support_site import db, event, publish

PG = os.environ.get("Q90_TEST_PG")


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("QUANT90_DB_URL", f"sqlite:///{tmp_path}/src.sqlite")
    monkeypatch.setenv("QUANT90_JWT_SECRET", "x" * 40)
    deps.reset_factory()
    yield
    deps.reset_factory()


def populate():
    s = db()
    past = date.today() - timedelta(days=9)
    for hs, as_, odds in ((2, 1, 2.1), (0, 1, 1.8), (1, 1, 3.4)):
        ev = event(s, hs, as_, "completed", past)
        publish(s, ev, odds=odds)
    P.settle_due(s)
    s.commit()
    s.close()


def targets(tmp_path):
    yield "sqlite", get_engine(f"sqlite:///{tmp_path}/dst.sqlite")
    if PG:
        with create_engine(PG).begin() as c:
            c.execute(text("DROP SCHEMA public CASCADE"))
            c.execute(text("CREATE SCHEMA public"))
        yield "postgres", get_engine(PG)


def test_migrate_preserves_rows_and_hash_chains(tmp_path):
    populate()
    src = get_engine()
    base = X.counts(src)
    assert base["published_pick"] == 3 and base["pick_settlement"] == 3
    for name, dst in targets(tmp_path):
        X.copy_db(src, dst)
        v = X.verify_equal(src, dst)
        assert v["counts_equal"], (name, v)
        assert v["chains_b"]["published_pick"]["ok"] and v["chains_b"]["published_pick"]["rows"] == 3
        with pytest.raises(RuntimeError, match="not empty"):       # a second run never merges or overwrites
            X.copy_db(src, dst)
        assert X.counts(dst) == base


def test_append_only_triggers_hold_on_target(tmp_path):
    populate()
    for name, dst in targets(tmp_path):
        X.copy_db(get_engine(), dst)
        with pytest.raises(DBAPIError):
            with dst.begin() as c:
                c.execute(update(PublishedPick).values(tier="vip"))
        with pytest.raises(DBAPIError):
            with dst.begin() as c:
                c.execute(PickSettlement.__table__.delete())
        assert X.counts(dst)["pick_settlement"] == 3, name


def test_backup_roundtrip_and_tamper_detected(tmp_path):
    populate()
    src = get_engine()
    blob = X.export_db(src)
    for name, dst in targets(tmp_path):
        X.import_db(dst, blob)
        v = X.verify_equal(src, dst)
        assert v["counts_equal"] and v["chains_b"]["published_pick"]["ok"], name
    # a backup whose ledger row was altered fails chain verification after restore
    import gzip, json
    data = json.loads(gzip.decompress(blob))
    data["tables"]["published_pick"][0]["snapshot"]["observed_odds"] = 9.9
    bad = gzip.compress(json.dumps(data).encode())
    scratch = get_engine(f"sqlite:///{tmp_path}/bad.sqlite")
    X.import_db(scratch, bad)
    assert not X.chain_status(scratch)["published_pick"]["ok"]


def test_cli_migrate_and_backup(tmp_path, monkeypatch, capsys):
    from quant90.cli import main
    populate()
    dst = f"sqlite:///{tmp_path}/cli.sqlite"
    assert main(["db-migrate", "--to", dst]) == 0
    assert main(["db-migrate", "--to", dst]) == 1                  # non-empty target refused
    assert main(["db-backup", "--out", str(tmp_path / "bk")]) == 2        # refuses to write user data unencrypted
    from cryptography.fernet import Fernet
    monkeypatch.setenv("BACKUP_KEY", Fernet.generate_key().decode())
    assert main(["db-backup", "--out", str(tmp_path / "bk")]) == 0
    assert (tmp_path / "bk" / "last_engine_backup.json").exists()
