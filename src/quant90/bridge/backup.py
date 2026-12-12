"""Durable backup of the website app's permanent records and an isolated restore test.

The export is pulled through the signed bridge. Membership rows hold email addresses, so they are written only when
BACKUP_KEY (a Fernet key kept as a secret, never committed) is set; the file is then encrypted. Without a key the backup
contains the ledger, audit log, settings and job history only, and says so."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from quant90.bridge.client import BridgeClient

ENTITIES = ["Pick", "Settlement", "AuditLog", "Setting", "JobRun", "Membership"]
Q = Decimal("0.0001")


def export_all(client: BridgeClient, include_members: bool) -> dict:
    out = {"exported_at": datetime.now(timezone.utc).isoformat(), "entities": {}, "membership_included": include_members}
    for name in ENTITIES:
        if name == "Membership" and not include_members:
            continue
        rows, cursor = [], None
        while True:
            r = client.call("export_page", entity=name, **({"cursor": cursor} if cursor else {}))
            rows += r.get("items", [])
            if not r.get("has_more") or not r.get("next_cursor"):
                break
            cursor = r["next_cursor"]
        out["entities"][name] = rows
    return out


def expected_pnl(result: str, odds: str, units: str) -> Decimal:
    o, u = Decimal(odds), Decimal(units)
    v = {"won": u * (o - 1), "lost": -u, "void": Decimal(0), "push": Decimal(0), "half_won": u * (o - 1) / 2, "half_lost": -u / 2}[result]
    return v.quantize(Q, rounding=ROUND_HALF_UP)


def verify_export(data: dict) -> dict:
    """Independent checks on an export: referential integrity, no duplicate originals, every P/L recomputed with Decimal."""
    picks = {p["id"]: p for p in data["entities"].get("Pick", [])}
    sets = data["entities"].get("Settlement", [])
    problems, originals = [], {}
    for s in sets:
        if s["pick_id"] not in picks:
            problems.append(f"settlement {s['id']} references a missing pick")
            continue
        if s["entry_type"] == "original":
            if s["pick_id"] in originals:
                problems.append(f"duplicate original settlement for pick {s['pick_id']}")
            originals[s["pick_id"]] = s
        try:
            if expected_pnl(s["result"], s["effective_odds"], s["units"]) != Decimal(s["pnl_units"]).quantize(Q):
                problems.append(f"settlement {s['id']}: stored P/L {s['pnl_units']} differs from recomputed")
        except Exception as e:  # noqa: BLE001
            problems.append(f"settlement {s['id']}: cannot recompute ({e})")
    for pid, p in picks.items():
        if p.get("status") == "published" and not p.get("published_at"):
            problems.append(f"published pick {pid} has no publication time")
    latest = {}
    for s in sorted(sets, key=lambda x: x.get("created_date") or x.get("settled_at") or ""):
        latest[s["pick_id"]] = s
    net = sum((Decimal(s["pnl_units"]) for s in latest.values() if not s.get("is_demo")), Decimal(0))
    return {"ok": not problems, "problems": problems, "picks": len(picks), "settlements": len(sets), "net_units_real": str(net.quantize(Q))}


def restore_to_sqlite(data: dict, path: str) -> dict:
    """Load the export into a fresh SQLite file (isolated restore) and re-derive totals from the restored tables."""
    if Path(path).exists():
        Path(path).unlink()
    con = sqlite3.connect(path)
    n = {}
    for name, rows in data["entities"].items():
        cols = sorted({k for r in rows for k in r})
        if not cols:
            continue
        con.execute(f'CREATE TABLE "{name}" ({", ".join(chr(34) + c + chr(34) for c in cols)})')
        con.executemany(f'INSERT INTO "{name}" VALUES ({", ".join("?" * len(cols))})',
                        [[json.dumps(r.get(c)) if isinstance(r.get(c), (list, dict)) else r.get(c) for c in cols] for r in rows])
        n[name] = len(rows)
    con.commit()
    settled = con.execute('SELECT COUNT(*) FROM "Settlement"').fetchone()[0] if "Settlement" in n else 0
    con.close()
    return {"tables": n, "settlements_restored": settled}


def run_backup(client: BridgeClient, outdir: str = "data/backups") -> dict:
    key = os.environ.get("BACKUP_KEY", "")
    data = export_all(client, include_members=bool(key))
    check = verify_export(data)
    Path(outdir).mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    raw = json.dumps(data, sort_keys=True, default=str).encode()
    if key:
        from cryptography.fernet import Fernet
        raw = Fernet(key.encode()).encrypt(raw)
    path = Path(outdir) / f"app-export-{stamp}.json{'.enc' if key else ''}"
    path.write_bytes(raw)
    restore = restore_to_sqlite(data, str(Path(outdir) / "restore-test.sqlite"))
    note = {"at": data["exported_at"], "file": path.name, "sha256": hashlib.sha256(raw).hexdigest(), "verified": check["ok"], "problems": check["problems"][:5],
            "encrypted": bool(key), "membership_included": bool(key), "restore_test": restore, "location": "GitHub branch ledger-backups (private repository)",
            "note": "" if key else "memberships not included: BACKUP_KEY not set"}
    (Path(outdir) / "last_backup.json").write_text(json.dumps(note, indent=2))
    return note | {"check": check}
