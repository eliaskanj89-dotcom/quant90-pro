"""Append-only, hash-chained prediction ledger."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from quant90.core.provenance import canonical_hash, utcnow
from quant90.storage.db import Prediction

GENESIS = "0" * 64
HASHED_FIELDS = ("fixture_id", "run_id", "model_id", "model_version", "family", "market_key",
                 "selection", "probability", "as_of", "created_at", "mode")


def _record_hash(prev_hash: str, rec: dict) -> str:
    payload = {k: (rec[k].isoformat() if isinstance(rec[k], datetime) else rec[k]) for k in HASHED_FIELDS}
    payload["probability"] = round(float(payload["probability"]), 10)
    return canonical_hash({"prev": prev_hash, **payload})


def last_hash(session: Session) -> str:
    row = session.execute(select(Prediction.record_hash).order_by(Prediction.seq.desc()).limit(1)).scalar()
    return row or GENESIS


def append(session: Session, records: list[dict]) -> int:
    """Append prediction records. Each needs the HASHED_FIELDS except created_at (set here)."""
    session.flush()
    prev = last_hash(session)
    now = utcnow()
    rows = []
    for rec in records:
        p = float(rec["probability"])
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"probability out of range: {p}")
        rec = {**rec, "probability": p, "created_at": rec.get("created_at", now)}
        h = _record_hash(prev, rec)
        rows.append({**{k: rec[k] for k in HASHED_FIELDS}, "prev_hash": prev, "record_hash": h})
        prev = h
    for i in range(0, len(rows), 5000):  # rows are inserted in chain order, so seq follows the chain
        session.execute(insert(Prediction), rows[i:i + 5000])
    session.flush()
    return len(rows)


def verify_chain(session: Session) -> tuple[bool, int, str | None]:
    """Recompute every hash. Returns (ok, rows_checked, first_bad_seq_or_None)."""
    prev = GENESIS
    n = 0
    for row in session.execute(select(Prediction).order_by(Prediction.seq)).scalars():
        rec = {k: getattr(row, k) for k in HASHED_FIELDS}
        for k in ("as_of", "created_at"):
            if rec[k].tzinfo is None:  # SQLite returns naive datetimes; they were stored as UTC
                from datetime import timezone
                rec[k] = rec[k].replace(tzinfo=timezone.utc)
        if row.prev_hash != prev or _record_hash(prev, rec) != row.record_hash:
            return False, n, str(row.seq)
        prev = row.record_hash
        n += 1
    return True, n, None
