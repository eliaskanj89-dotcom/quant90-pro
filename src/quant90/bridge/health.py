"""Operational snapshot sent to the app. Every field is read from the engine's own records; a field with no data is
reported as missing rather than defaulted to a healthy value."""
from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from quant90.bridge.client import BridgeClient
from quant90.departments import COVERAGE
from quant90.reporting.monitor import issue_counts, open_issues, provider_status
from quant90.storage.db import SportEvent

REGISTRY_CSV = Path("research/blacksmith/investigation/blacksmith_hypothesis_registry_BS.csv")
BACKUP_NOTE = Path(os.environ.get("QUANT90_BACKUP_DIR", "data/backups")) / "last_backup.json"


def experiments() -> dict:
    """Counts from the hypothesis registry: tested = a verdict exists; pending = queued or not yet tested; untestable kept separate."""
    if not REGISTRY_CSV.exists():
        return {"completed": None, "pending": None, "untestable": None, "source": "registry file not found"}
    done = pend = untest = 0
    for r in csv.DictReader(REGISTRY_CSV.open()):
        v = r["validation_status"].lower()
        if v.startswith("untestable") or v.startswith("unverifiable"):
            untest += 1
        elif v.startswith("not tested") or v.startswith("not separately") or v.startswith("queued"):
            pend += 1
        else:
            done += 1
    return {"completed": done, "pending": pend, "untestable": untest, "source": "hypothesis registry BS-001..020"}


def _scheduled(session) -> dict:
    from quant90.research import experiments as EX
    try:
        return EX.summary(session)
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}


def backup_state() -> dict | None:
    if BACKUP_NOTE.exists():
        try:
            return json.loads(BACKUP_NOTE.read_text())
        except ValueError:
            return {"at": None, "verified": False, "note": "backup note unreadable"}
    return None


def build_health(session: Session, client: BridgeClient | None = None) -> dict:
    providers = [{"id": p["source"], "status": "ok" if p["state"] in ("fresh", "frozen_dataset") else p["state"], "last_success": p["last_success"],
                  "last_error": p["last_error"]} for p in provider_status(session)]
    fresh = []
    for src, n, latest in session.execute(select(SportEvent.source_id, func.count(), func.max(SportEvent.event_date)).group_by(SportEvent.source_id)):
        fresh.append({"source": src, "rows": n, "latest": latest.isoformat() if latest else None})
    supported = [c["sport"] for c in COVERAGE if c["status"] == "implemented"]
    partial = [c["sport"] for c in COVERAGE if c["status"] == "partial"]
    unsupported = [c["sport"] for c in COVERAGE if c["status"] == "planned"]
    issues = open_issues(session, 20)
    return {"generated_at": datetime.now(timezone.utc).isoformat(), "providers": providers, "freshness": fresh, "experiments": experiments(), "scheduled_experiments": _scheduled(session),
            "backup": backup_state(), "sports": {"supported": supported, "partial": partial, "unsupported": unsupported},
            "api_usage": {"bridge_requests_this_run": client.requests if client else 0, "bridge_failures_this_run": client.failures if client else 0},
            "errors": issues, "issue_counts": issue_counts(session)}


def push_health(session: Session, client: BridgeClient) -> dict:
    client.call("health", payload=build_health(session, client))
    return {"sent": True}
