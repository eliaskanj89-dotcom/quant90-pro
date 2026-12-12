"""Database-independent copy, export and restore (SQLite <-> PostgreSQL).

Used to (1) migrate the engine database off SQLite/the Actions cache to a durable PostgreSQL, (2) write verified logical
backups, (3) restore them into a scratch database. Rows are copied exactly, so hash chains stay valid; verification re-walks
every chain afterwards. A target that already holds data is refused (nothing is ever merged or overwritten)."""
from __future__ import annotations

import gzip
import hashlib
import json
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import Engine, MetaData, insert, select, func
from sqlalchemy.types import JSON

from quant90.storage import db as _db  # noqa: F401  registers the core tables
from quant90.storage import commercial as _c  # noqa: F401  registers the commercial tables
from quant90.storage.db import Base, init_db

CHUNK = 2000


def tables():
    return list(Base.metadata.sorted_tables)


def counts(engine: Engine) -> dict[str, int]:
    out = {}
    with engine.connect() as c:
        for t in tables():
            out[t.name] = c.execute(select(func.count()).select_from(t)).scalar() or 0
    return out


def copy_db(src: Engine, dst: Engine) -> dict:
    """Copy every table src -> dst. Refuses a target that already has rows."""
    init_db(dst)
    have = {k: v for k, v in counts(dst).items() if v}
    if have:
        raise RuntimeError(f"target database is not empty ({have}); refusing to merge")
    n = {}
    with src.connect() as s, dst.begin() as d:
        for t in tables():
            rows = s.execute(select(t)).mappings().all()
            for i in range(0, len(rows), CHUNK):
                d.execute(insert(t), [dict(r) for r in rows[i:i + CHUNK]])
            n[t.name] = len(rows)
    return n


def _enc(v):
    if isinstance(v, (datetime, date, time)):
        return {"$t": type(v).__name__, "v": v.isoformat()}
    if isinstance(v, Decimal):
        return {"$t": "Decimal", "v": str(v)}
    if isinstance(v, bytes):
        return {"$t": "bytes", "v": v.hex()}
    return v


def _dec(v):
    if isinstance(v, dict) and "$t" in v:
        k, x = v["$t"], v["v"]
        return {"datetime": datetime.fromisoformat, "date": date.fromisoformat, "time": time.fromisoformat, "Decimal": Decimal, "bytes": bytes.fromhex}[k](x)
    return v


def export_db(engine: Engine) -> bytes:
    """Gzipped JSON of every table; JSON-typed column values are kept as JSON."""
    out = {"format": 1, "exported_at": datetime.utcnow().isoformat(), "tables": {}}
    with engine.connect() as c:
        for t in tables():
            rows = []
            for r in c.execute(select(t)).mappings():
                rows.append({k: (v if isinstance(t.c[k].type, JSON) else _enc(v)) for k, v in r.items()})
            out["tables"][t.name] = rows
    return gzip.compress(json.dumps(out, sort_keys=True, default=str).encode())


def import_db(engine: Engine, blob: bytes) -> dict:
    data = json.loads(gzip.decompress(blob))
    init_db(engine)
    if any(counts(engine).values()):
        raise RuntimeError("target database is not empty; refusing to merge")
    n = {}
    with engine.begin() as d:
        for t in tables():
            rows = [{k: (v if isinstance(t.c[k].type, JSON) else _dec(v)) for k, v in r.items() if k in t.c} for r in data["tables"].get(t.name, [])]
            for i in range(0, len(rows), CHUNK):
                d.execute(insert(t), rows[i:i + CHUNK])
            n[t.name] = len(rows)
    return n


def chain_status(engine: Engine) -> dict:
    """Re-walk the hash chains of the publication ledger and the prospective forecast archive."""
    from sqlalchemy.orm import Session
    from quant90.services import publishing as P
    res = {}
    with Session(engine) as s:
        ok, n, bad = P.verify_chain(s)
        res["published_pick"] = {"ok": ok, "rows": n, "first_bad_seq": bad}
        try:
            from quant90.services import prospective as PR
            ok2, n2, bad2 = PR.verify_chain(s)
            res["prospective_forecast"] = {"ok": ok2, "rows": n2, "first_bad_seq": bad2}
        except Exception as e:  # noqa: BLE001
            res["prospective_forecast"] = {"ok": None, "note": f"not verified: {type(e).__name__}"}
    return res


def verify_equal(a: Engine, b: Engine) -> dict:
    ca, cb = counts(a), counts(b)
    return {"counts_equal": ca == cb, "diff": {k: (ca[k], cb.get(k)) for k in ca if ca[k] != cb.get(k)}, "chains_a": chain_status(a), "chains_b": chain_status(b)}


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()
