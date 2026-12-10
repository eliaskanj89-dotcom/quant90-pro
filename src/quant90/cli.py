"""QUANT90 command line. Research and paper-testing only: nothing here places a wager."""
from __future__ import annotations

import argparse
import json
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
    for name, ad in (("openfootball_ucl", OpenFootballUCL(root / "openfootball" / "champions-league")),
                     ("statsbomb_open", StatsBombOpenData(root / "statsbomb" / "open-data"))):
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


def cmd_monitor(_a) -> int:
    from quant90.reporting.monitor import issue_counts, open_issues, provider_status
    with _session() as s:
        print(json.dumps({"providers": provider_status(s), "issue_counts": issue_counts(s),
                          "open_issues": open_issues(s, 20)}, indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="quant90", description=BANNER)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db", help="create tables and ledger triggers").set_defaults(fn=cmd_init_db)
    f = sub.add_parser("fetch", help="download/sync raw historical data from the original sources")
    f.add_argument("--from-season", type=int, default=1993)
    f.add_argument("--to-season", type=int, default=2026)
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
    sub.add_parser("monitor", help="provider health, staleness and reconciliation issues").set_defaults(fn=cmd_monitor)
    sub.add_parser("verify-ledger", help="recompute the prediction ledger hash chain").set_defaults(fn=cmd_verify_ledger)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    print(BANNER, file=sys.stderr)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
