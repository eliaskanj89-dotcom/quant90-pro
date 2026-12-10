"""SQLite backup, verification and restore (the local and single-server database).

A backup is a consistent copy made with SQLite's online backup API (safe while the app is running), plus a manifest with
the SHA-256, size, row counts and the head of the publication chain at backup time. Verification checks the file hash,
SQLite's integrity check, the manifest row counts and the hash chains. Restore never overwrites an existing file.
PostgreSQL deployments use the provider's backups or `pg_dump`; see docs/20-database-and-backups.md."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

COUNT_TABLES = ("published_pick", "pick_settlement", "audit_log", "prospective_forecast", "app_user", "research_entry", "sport_event")


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _counts(con: sqlite3.Connection) -> dict:
    out = {}
    for t in COUNT_TABLES:
        try:
            out[t] = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except sqlite3.OperationalError:
            out[t] = None
    return out


def _chain_head(con: sqlite3.Connection) -> str | None:
    try:
        r = con.execute("SELECT hash FROM published_pick ORDER BY seq DESC LIMIT 1").fetchone()
    except sqlite3.OperationalError:
        return None
    return r[0] if r else None


def make_backup(db_path: str | Path, out_dir: str | Path) -> Path:
    src = Path(db_path)
    if not src.exists():
        raise FileNotFoundError(src)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    dest = out / f"quant90-{stamp}.sqlite"
    s, d = sqlite3.connect(src), sqlite3.connect(dest)
    try:
        s.backup(d)
        d.commit()
        manifest = {"created_at": stamp, "source": src.name, "sha256": None, "bytes": None, "counts": _counts(d), "chain_head": _chain_head(d)}
    finally:
        s.close()
        d.close()
    manifest["sha256"], manifest["bytes"] = _sha(dest), dest.stat().st_size
    (dest.with_suffix(".manifest.json")).write_text(json.dumps(manifest, indent=1))
    return dest


def verify_backup(path: str | Path) -> dict:
    p = Path(path)
    mf = p.with_suffix(".manifest.json")
    res = {"file": str(p), "ok": False, "checks": {}}
    if not p.exists() or not mf.exists():
        res["checks"]["files_present"] = False
        return res
    m = json.loads(mf.read_text())
    res["checks"]["sha256_matches"] = _sha(p) == m["sha256"]
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    try:
        res["checks"]["sqlite_integrity"] = con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        res["checks"]["counts_match_manifest"] = _counts(con) == m["counts"]
        res["checks"]["chain_head_matches"] = _chain_head(con) == m["chain_head"]
        res["checks"]["publication_chain_valid"] = _verify_chain(con)
    finally:
        con.close()
    res["ok"] = all(res["checks"].values())
    res["manifest"] = m
    return res


def _verify_chain(con: sqlite3.Connection) -> bool:
    from quant90.services.publishing import _hash
    try:
        rows = con.execute("SELECT seq, entry_id, snapshot, published_at, prev_hash, hash FROM published_pick ORDER BY seq").fetchall()
    except sqlite3.OperationalError:
        return True
    prev = "0" * 64
    for seq, entry_id, snap, at, ph, h in rows:
        when = datetime.fromisoformat(at.replace(" ", "T"))
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if ph != prev or h != _hash(prev, seq, entry_id, json.loads(snap), when):
            return False
        prev = h
    return True


def restore_backup(path: str | Path, target: str | Path) -> Path:
    """Restore into a NEW file; refuses to overwrite. Verifies first."""
    v = verify_backup(path)
    if not v["ok"]:
        raise ValueError(f"backup failed verification: {v['checks']}")
    t = Path(target)
    if t.exists():
        raise FileExistsError(f"{t} exists; restore never overwrites. Move it aside first.")
    t.parent.mkdir(parents=True, exist_ok=True)
    s, d = sqlite3.connect(f"file:{path}?mode=ro", uri=True), sqlite3.connect(t)
    try:
        s.backup(d)
    finally:
        s.close()
        d.close()
    return t


def recovery_test(db_path: str | Path, work_dir: str | Path) -> dict:
    """Backup -> verify -> restore to a scratch file -> compare counts. Run on a schedule and before any migration."""
    b = make_backup(db_path, work_dir)
    v = verify_backup(b)
    scratch = Path(work_dir) / (b.stem + ".restored.sqlite")
    restore_backup(b, scratch)
    con = sqlite3.connect(scratch)
    try:
        same = _counts(con) == json.loads(b.with_suffix(".manifest.json").read_text())["counts"]
    finally:
        con.close()
    scratch.unlink()
    return {"backup": str(b), "verified": v["ok"], "restore_counts_match": same, "ok": v["ok"] and same}
