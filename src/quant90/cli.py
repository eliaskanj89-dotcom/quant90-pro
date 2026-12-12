"""QUANT90 command line. Research and paper-testing only: nothing here places a wager."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
import sys
from pathlib import Path

BANNER = "QUANT90 GLOBAL - research and paper-testing only. No bookmaker accounts, no wagers, no real money."


def _session():
    from quant90.storage.db import get_engine, init_db, session_factory
    engine = get_engine()
    init_db(engine)
    return session_factory(engine)()


def cmd_init_db(_a) -> int:
    from quant90.storage.db import db_url
    _session().close()
    print(f"database ready: {db_url()}")
    return 0


def cmd_fetch(a) -> int:
    """Acquire raw data. Each source reports success or the exact failure; nothing is substituted."""
    from quant90.adapters.base import ProviderBlocked
    from quant90.adapters.football_data_uk import DIVISIONS, FootballDataUK, season_code
    from quant90.adapters.openfootball_ucl import OpenFootballUCL
    from quant90.adapters.statsbomb import StatsBombOpenData
    from quant90.ingest.pipeline import data_dir
    root = data_dir() / "raw"
    results = {}
    open_data = () if getattr(a, "football_data_only", False) else (
        ("openfootball_ucl", OpenFootballUCL(root / "openfootball" / "champions-league")),
        ("statsbomb_open", StatsBombOpenData(root / "statsbomb" / "open-data")))
    for name, ad in open_data:
        try:
            results[name] = {"status": "ok", "commit": ad.sync()}
        except ProviderBlocked as exc:
            results[name] = {"status": "blocked", "detail": str(exc)}
    fd = FootballDataUK(root / "football_data_uk")
    got, failed = 0, []
    for div in DIVISIONS:
        for y in range(a.from_season, a.to_season + 1):
            try:
                fd.download(div, season_code(y))
                got += 1
            except ProviderBlocked as exc:
                failed.append(str(exc))
                if len(failed) >= 3 and got == 0:
                    break
        if len(failed) >= 3 and got == 0:
            break
    results["football_data_uk"] = {"status": "ok" if not failed else ("blocked" if got == 0 else "partial"),
                                   "downloaded": got, "failures": failed[:5]}
    print(json.dumps(results, indent=2))
    return 0 if all(v["status"] == "ok" for v in results.values()) else 2


def cmd_ingest(_a) -> int:
    from quant90.ingest.pipeline import ingest_all
    with _session() as s:
        out = ingest_all(s)
    print(json.dumps(out, indent=2, default=str))
    return 0


def cmd_coverage(a) -> int:
    from quant90.reporting.coverage import coverage_matrix, coverage_summary
    with _session() as s:
        df = coverage_matrix(s) if a.full else coverage_summary(s)
    if a.csv:
        df.to_csv(a.csv, index=False)
        print(f"written {a.csv}")
    else:
        print(df.to_string(index=False) if a.full else df.T.to_string())
    return 0


def cmd_health(a) -> int:
    from quant90.ingest.pipeline import data_dir
    from quant90.reporting.health import source_health
    with _session() as s:
        rows = source_health(s, data_dir(), check_network=not a.offline)
    print(json.dumps(rows, indent=2, default=str))
    return 0


def cmd_verify_ledger(_a) -> int:
    from quant90.core.ledger import verify_chain
    with _session() as s:
        ok, n, bad = verify_chain(s)
    print(json.dumps({"ok": ok, "rows_checked": n, "first_bad_seq": bad}))
    return 0 if ok else 1


def cmd_backtest(a) -> int:
    from quant90.backtest.walkforward import Config, run_backtest
    cfg = Config(test_from=a.test_from, write_ledger=not a.no_ledger, bootstrap=a.bootstrap)
    with _session() as s:
        r = run_backtest(s, cfg)
    print(json.dumps({k: r[k] for k in ("run_id", "n_test_fixtures", "n_common", "abstained", "vs_market")}, indent=2, default=str))
    return 0


def cmd_report(a) -> int:
    from quant90.reporting.report import backtest_markdown, latest_run
    with _session() as s:
        run = latest_run(s, a.run_id)
        if run is None:
            print("no backtest run found; run `quant90 backtest` first", file=sys.stderr)
            return 1
        md = backtest_markdown(run)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(md)
        print(f"written {a.out}")
    else:
        print(md)
    return 0


def cmd_mcp(_a) -> int:
    from quant90.mcp_server.server import main as mcp_main
    mcp_main()
    return 0


def cmd_sync(a) -> int:
    """Refresh every free source; each source is isolated so one failure never blocks the rest."""
    import time as _t
    from quant90.ingest.multisport import sync_all
    from quant90.ingest.pipeline import data_dir
    from quant90.reporting.monitor import provider_status
    sources = a.sources.split(",") if a.sources else None
    while True:
        with _session() as s:
            res = sync_all(s, data_dir(), sources, download=not a.no_download)
            status = provider_status(s)
        print(json.dumps({"results": res, "health": status}, indent=2, default=str))
        if not a.loop:
            return 0 if all(r["status"] == "ok" for r in res) else 2
        _t.sleep(a.interval)


def cmd_collect(a) -> int:
    """QUANT90 GLOBAL collector: every source on its own cadence (scheduled polling, not a live stream)."""
    from quant90.ingest.global_ingest import collect
    from quant90.ingest.pipeline import data_dir
    from quant90.reporting.monitor import provider_status
    import time as _t
    sources = a.sources.split(",") if a.sources else None
    while True:
        with _session() as s:
            res = collect(s, data_dir(), sources, download=not a.no_download, force=a.force)
            status = provider_status(s)
        print(json.dumps({"results": res, "health": status}, indent=2, default=str), flush=True)
        if not a.loop:
            break
        _t.sleep(a.interval)
    if a.summary:
        with open(a.summary, "a") as fh:
            fh.write("| source | status | new events | note |\n|---|---|---|---|\n")
            for r in res:
                note = str(r.get("error") or r.get("reconciliation") or r.get("ratings") or "")[:160].replace("|", "/")
                fh.write(f"| {r['source']} | {r['status']} | {r.get('new_events', r.get('fixtures_written', ''))} | {note} |\n")
    bad = [r for r in res if r["status"] == "failed"]
    return 2 if bad else 0


def cmd_create_admin(a) -> int:
    """Create or reset an administrator. The password is read from the prompt or QUANT90_ADMIN_PASSWORD, never argv."""
    import getpass
    import os
    from datetime import date, datetime, timezone
    from quant90.api import security
    from quant90.api.settings import seed_plans
    from quant90.storage.commercial import AppUser, Subscription
    from sqlalchemy import select
    pw = os.environ.get("QUANT90_ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    if (problem := security.password_problem(pw, a.email)):
        print(problem)
        return 2
    now = datetime.now(timezone.utc)
    with _session() as s:
        seed_plans(s)
        u = s.execute(select(AppUser).where(AppUser.email == a.email.lower())).scalar()
        if u is None:
            u = AppUser(email=a.email.lower(), password_hash=security.hash_password(pw), role="admin", display_name="Admin",
                        date_of_birth=date(1970, 1, 1), country="XX", age_confirmed_at=now, terms_accepted_at=now, created_at=now)
            s.add(u)
            s.flush()
            s.add(Subscription(user_id=u.id, plan_code="vip", status="active", provider="manual", updated_at=now))
        else:
            u.password_hash, u.role, u.token_version = security.hash_password(pw), "admin", u.token_version + 1
        s.commit()
    print(f"administrator ready: {a.email}")
    return 0


def cmd_paper_forecast(a) -> int:
    """Record locked pre-event forecasts for scheduled events. No wager, no selection: forecasts only."""
    from quant90.services import prospective as PR
    with _session() as s:
        res = PR.issue_forecasts(s, horizon_days=a.days)
        s.commit()
    print(json.dumps(res))
    return 0


def cmd_paper_evaluate(_a) -> int:
    from quant90.services import prospective as PR
    with _session() as s:
        print(json.dumps(PR.evaluate(s), indent=2, default=str))
    return 0


def cmd_seed_demo(_a) -> int:
    """Local preview data. Writes generated demo passwords to data/demo_credentials.txt (git-ignored)."""
    from pathlib import Path
    from quant90.services.demo import seed_demo
    with _session() as s:
        out = seed_demo(s)
    p = Path("data/demo_credentials.txt")
    p.parent.mkdir(exist_ok=True)
    p.write_text("\n".join(f"demo-{k}@quant90.invalid  {v}" for k, v in out["credentials"].items()) + "\n")
    print(json.dumps({"settled_demo_picks": out["settled_demo_picks"], "credentials_file": str(p)}))
    return 0


def cmd_publish_due(_a) -> int:
    from quant90.services import publishing as P
    with _session() as s:
        ids = P.publish_due(s)
        n = P.settle_due(s)
        s.commit()
    print(json.dumps({"published": ids, "settled": n}))
    return 0


def cmd_serve(a) -> int:
    import uvicorn
    uvicorn.run("quant90.api.app:create_app", factory=True, host=a.host, port=a.port)
    return 0


def _sqlite_path() -> str:
    from quant90.storage.db import db_url
    u = db_url()
    if not u.startswith("sqlite:///"):
        raise SystemExit("backup commands handle SQLite; for PostgreSQL use your provider's backups or pg_dump (docs/20)")
    return u.removeprefix("sqlite:///")


def cmd_backup(a) -> int:
    from quant90.storage import backup as B
    b = B.make_backup(_sqlite_path(), a.dir)
    print(json.dumps(B.verify_backup(b), indent=1, default=str))
    return 0


def cmd_backup_verify(a) -> int:
    from quant90.storage import backup as B
    r = B.verify_backup(a.file)
    print(json.dumps(r, indent=1, default=str))
    return 0 if r["ok"] else 1


def cmd_restore(a) -> int:
    from quant90.storage import backup as B
    print(B.restore_backup(a.file, a.to))
    return 0


def cmd_recovery_test(a) -> int:
    from quant90.storage import backup as B
    r = B.recovery_test(_sqlite_path(), a.dir)
    print(json.dumps(r, indent=1))
    return 0 if r["ok"] else 1


def cmd_experiments(a) -> int:
    """Run pre-registered experiments that are due (research only; results are append-only, negatives included)."""
    from quant90.research import experiments as EX
    with _session() as s:
        if a.list:
            print(json.dumps(EX.summary(s), indent=2, default=str))
            return 0
        out = EX.run_due(s, only=a.only.split(",") if a.only else None, force=a.force)
        s.commit()
    print(json.dumps(out, indent=2))
    return 0 if all(o.get("status") != "failed" for o in out) else 1


def cmd_db_migrate(a) -> int:
    """Copy the whole engine database to another database (e.g. SQLite -> PostgreSQL) and verify counts and hash chains."""
    from quant90.storage import portable as X
    from quant90.storage.db import get_engine
    dst_url = a.to or os.environ.get("DATABASE_URL", "")
    if not dst_url:
        print("target missing: pass --to or set DATABASE_URL", file=sys.stderr)
        return 2
    src, dst = get_engine(a.src), get_engine(dst_url)
    try:
        n = X.copy_db(src, dst)
    except RuntimeError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    v = X.verify_equal(src, dst)
    print(json.dumps({"copied": n, "verify": v}, indent=2, default=str))
    return 0 if v["counts_equal"] and all(c.get("ok") in (True, None) for c in v["chains_b"].values()) else 1


def cmd_db_backup(a) -> int:
    """Logical backup of the engine database, verified by restoring it into a scratch SQLite database."""
    import tempfile
    from quant90.storage import portable as X
    from quant90.storage.db import get_engine
    from datetime import datetime, timezone
    key = os.environ.get("BACKUP_KEY", "")
    if not key and not a.allow_plain:
        print("refused: the engine database contains user accounts; set BACKUP_KEY (Fernet key) so the backup is encrypted", file=sys.stderr)
        return 2
    eng = get_engine()
    blob = X.export_db(eng)
    with tempfile.TemporaryDirectory() as td:
        scratch = get_engine(f"sqlite:///{td}/restore.sqlite")
        X.import_db(scratch, blob)
        v = X.verify_equal(eng, scratch)
    ok = v["counts_equal"] and all(c.get("ok") in (True, None) for c in v["chains_b"].values())
    raw, suffix = blob, ".json.gz"
    if key:
        from cryptography.fernet import Fernet
        raw, suffix = Fernet(key.encode()).encrypt(blob), ".json.gz.enc"
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    name = f"engine-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}{suffix}"
    (out / name).write_bytes(raw)
    note = {"file": name, "sha256": X.sha(raw), "encrypted": bool(key), "verified": ok, "restore_test": v}
    (out / "last_engine_backup.json").write_text(json.dumps(note, indent=2, default=str))
    print(json.dumps(note, indent=2, default=str))
    return 0 if ok else 1


def cmd_bridge_sync(a) -> int:
    from quant90.bridge.client import BridgeClient, BridgeError
    from quant90.bridge.sync import run_sync
    try:
        client = BridgeClient()
    except BridgeError as e:
        print(f"bridge not configured: {e}", file=sys.stderr)
        return 2
    with _session() as s:
        out = run_sync(s, client, interval_minutes=a.interval, runner=a.runner)
    print(json.dumps(out, indent=2, default=str))
    return 0 if out["status"] != "failed" else 1


def cmd_bridge_health(_a) -> int:
    from quant90.bridge.client import BridgeClient, BridgeError
    from quant90.bridge.health import push_health
    try:
        client = BridgeClient()
    except BridgeError as e:
        print(f"bridge not configured: {e}", file=sys.stderr)
        return 2
    with _session() as s:
        print(json.dumps(push_health(s, client)))
    return 0


def cmd_bridge_backup(a) -> int:
    from quant90.bridge.backup import run_backup
    from quant90.bridge.client import BridgeClient, BridgeError
    try:
        client = BridgeClient()
    except BridgeError as e:
        print(f"bridge not configured: {e}", file=sys.stderr)
        return 2
    started = datetime.now(timezone.utc)
    note = run_backup(client, a.out)
    print(json.dumps(note, indent=2, default=str))
    try:  # the website shows backup status from this heartbeat, not from a file on a runner that no longer exists
        client.call("heartbeat", job="bridge-backup", status="success" if note["verified"] else "failed", started_at=started.isoformat(),
                    finished_at=datetime.now(timezone.utc).isoformat(), detail=f"{note['file']} verified={note['verified']} encrypted={note['encrypted']} restore={note['restore_test']}"[:1000],
                    metrics={"interval_minutes": 1440, "sha256": note["sha256"], "membership_included": note["membership_included"]}, runner="github-actions")
    except BridgeError as e:
        print(f"heartbeat failed: {e}", file=sys.stderr)
    return 0 if note["verified"] else 1


def cmd_monitor(_a) -> int:
    from quant90.reporting.monitor import issue_counts, open_issues, provider_status
    with _session() as s:
        print(json.dumps({"providers": provider_status(s), "issue_counts": issue_counts(s),
                          "open_issues": open_issues(s, 20)}, indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="quant90", description=BANNER)
    sub = p.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("experiments", help="run due pre-registered experiments (research only, append-only results)")
    ex.add_argument("--only", default="")
    ex.add_argument("--force", action="store_true")
    ex.add_argument("--list", action="store_true")
    ex.set_defaults(fn=cmd_experiments)
    dm = sub.add_parser("db-migrate", help="copy the engine database to another database and verify counts and hash chains")
    dm.add_argument("--from", dest="src", default=None, help="source URL (default QUANT90_DB_URL)")
    dm.add_argument("--to", default=None, help="target URL (default DATABASE_URL)")
    dm.set_defaults(fn=cmd_db_migrate)
    dbk = sub.add_parser("db-backup", help="verified logical backup of the engine database (encrypted when BACKUP_KEY is set)")
    dbk.add_argument("--out", default="data/backups")
    dbk.add_argument("--allow-plain", action="store_true", help="write an unencrypted backup (local use only)")
    dbk.set_defaults(fn=cmd_db_backup)
    br = sub.add_parser("bridge-sync", help="push research, pull review decisions, release due publications, push settlements, report a heartbeat")
    br.add_argument("--interval", type=int, default=15, help="expected minutes between runs (used by the app to flag overdue jobs)")
    br.add_argument("--runner", default="local")
    br.set_defaults(fn=cmd_bridge_sync)
    sub.add_parser("bridge-health", help="send an operational snapshot to the website app").set_defaults(fn=cmd_bridge_health)
    bb = sub.add_parser("bridge-backup", help="export the app's permanent records, verify them independently and run an isolated restore")
    bb.add_argument("--out", default="data/backups")
    bb.set_defaults(fn=cmd_bridge_backup)
    sub.add_parser("init-db", help="create tables and ledger triggers").set_defaults(fn=cmd_init_db)
    f = sub.add_parser("fetch", help="download/sync raw historical data from the original sources")
    f.add_argument("--from-season", type=int, default=1993)
    f.add_argument("--to-season", type=int, default=2026)
    f.add_argument("--football-data-only", action="store_true", help="skip openfootball and StatsBomb (faster; for local previews)")
    f.set_defaults(fn=cmd_fetch)
    sub.add_parser("ingest", help="load raw data into the database (idempotent)").set_defaults(fn=cmd_ingest)
    c = sub.add_parser("coverage", help="data coverage matrix")
    c.add_argument("--full", action="store_true", help="per competition-season cells instead of a summary")
    c.add_argument("--csv")
    c.set_defaults(fn=cmd_coverage)
    h = sub.add_parser("health", help="source health and freshness")
    h.add_argument("--offline", action="store_true")
    h.set_defaults(fn=cmd_health)
    b = sub.add_parser("backtest", help="walk-forward backtest of baseline models vs the Pinnacle close")
    b.add_argument("--test-from", default="2014/15")
    b.add_argument("--bootstrap", type=int, default=2000)
    b.add_argument("--no-ledger", action="store_true", help="do not append predictions to the ledger")
    b.set_defaults(fn=cmd_backtest)
    r = sub.add_parser("report", help="markdown report of a backtest run (latest by default)")
    r.add_argument("--run-id")
    r.add_argument("--out")
    r.set_defaults(fn=cmd_report)
    sub.add_parser("mcp", help="run the MCP server on stdio (for Claude)").set_defaults(fn=cmd_mcp)
    ca = sub.add_parser("create-admin", help="create or reset the administrator account")
    ca.add_argument("email")
    ca.set_defaults(fn=cmd_create_admin)
    pf = sub.add_parser("paper-forecast", help="record locked pre-event forecasts for scheduled events (paper testing)")
    pf.add_argument("--days", type=int, default=7, help="how many days ahead")
    pf.set_defaults(fn=cmd_paper_forecast)
    sub.add_parser("paper-evaluate", help="score recorded forecasts against official results").set_defaults(fn=cmd_paper_evaluate)
    sub.add_parser("seed-demo", help="LOCAL PREVIEW ONLY: flagged demo members and picks").set_defaults(fn=cmd_seed_demo)
    sub.add_parser("publish-due", help="publish scheduled entries and settle finished picks").set_defaults(fn=cmd_publish_due)
    sv = sub.add_parser("serve", help="run the website API (and built frontend)")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8000)
    sv.set_defaults(fn=cmd_serve)
    co = sub.add_parser("collect", help="QUANT90 GLOBAL collector: all sources, each on its own minimum interval")
    co.add_argument("--sources", help="comma-separated source ids (default: all)")
    co.add_argument("--no-download", action="store_true")
    co.add_argument("--force", action="store_true", help="ignore each source's minimum polling interval")
    co.add_argument("--summary", help="append a markdown table (e.g. $GITHUB_STEP_SUMMARY)")
    co.add_argument("--loop", action="store_true", help="keep running (always-on machine); sources still obey their intervals")
    co.add_argument("--interval", type=int, default=900, help="seconds between passes with --loop")
    co.set_defaults(fn=cmd_collect)
    sy = sub.add_parser("sync", help="refresh multi-sport sources (NFL, F1, MLB, NBA history, internationals)")
    sy.add_argument("--sources", help="comma-separated source ids")
    sy.add_argument("--no-download", action="store_true", help="re-ingest local files only")
    sy.add_argument("--loop", action="store_true", help="keep running")
    sy.add_argument("--interval", type=int, default=3600, help="seconds between loops")
    sy.set_defaults(fn=cmd_sync)
    bk = sub.add_parser("backup", help="consistent SQLite backup with manifest, then verify it")
    bk.add_argument("--dir", default="data/backups")
    bk.set_defaults(fn=cmd_backup)
    bv = sub.add_parser("backup-verify", help="verify a backup file (hash, integrity, counts, publication chain)")
    bv.add_argument("file")
    bv.set_defaults(fn=cmd_backup_verify)
    rs = sub.add_parser("restore", help="restore a verified backup into a NEW file (never overwrites)")
    rs.add_argument("file")
    rs.add_argument("--to", required=True)
    rs.set_defaults(fn=cmd_restore)
    rt = sub.add_parser("recovery-test", help="backup, verify, restore to scratch and compare counts")
    rt.add_argument("--dir", default="data/backups")
    rt.set_defaults(fn=cmd_recovery_test)
    sub.add_parser("monitor", help="provider health, staleness and reconciliation issues").set_defaults(fn=cmd_monitor)
    sub.add_parser("verify-ledger", help="recompute the prediction ledger hash chain").set_defaults(fn=cmd_verify_ledger)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    print(BANNER, file=sys.stderr)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
