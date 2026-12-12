"""Scheduled, reproducible, pre-registered experiments. Research only: nothing here creates a publication.

Every run stores: experiment id and spec version, code version, parameters, a fingerprint of the exact data used, the result
and a verdict decided by a rule written in advance (the `rule` text of the spec). Runs are append-only: a negative or
inconclusive result is kept exactly like a positive one. Parameters (bands, split date, seeds) are fixed in the spec BEFORE
the data is looked at; changing them means a new spec version, never an edit.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Callable

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from quant90.core.odds import devig
from quant90.storage.commercial import ExperimentRun
from quant90.storage.db import Fixture, PriceObservation


@dataclass(frozen=True)
class Spec:
    id: str
    version: str
    hypothesis: str
    rule: str            # the decision rule, written before any run
    params: dict
    min_rows: int
    cadence_days: int
    fn: Callable[[Session, dict], dict]


def code_version() -> str:
    if v := os.environ.get("GITHUB_SHA"):
        return v[:12]
    try:
        return subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def closing_1x2(session: Session, bookmaker: str = "pinnacle") -> list[dict]:
    """Final results joined to the bookmaker's closing 1X2 prices. Rows without all three prices or a final score are skipped."""
    fx = {f.id: f for f in session.execute(select(Fixture).where(Fixture.status == "completed", Fixture.fthg.is_not(None), Fixture.ftag.is_not(None))).scalars()}
    q = select(PriceObservation).where(PriceObservation.bookmaker_id == bookmaker, PriceObservation.market_key == "FT:1X2",
                                       PriceObservation.phase == "closing", PriceObservation.in_play.is_(False))
    px: dict[str, dict[str, float]] = {}
    for o in session.execute(q).scalars():
        if o.fixture_id in fx and o.odds_decimal and o.odds_decimal > 1.0:
            px.setdefault(o.fixture_id, {})[o.selection] = o.odds_decimal
    rows = []
    for fid, d in px.items():
        if set(d) >= {"H", "D", "A"}:
            f = fx[fid]
            res = "H" if f.fthg > f.ftag else "A" if f.fthg < f.ftag else "D"
            rows.append({"fixture_id": fid, "date": f.match_date, "competition": f.competition_id, "H": d["H"], "D": d["D"], "A": d["A"], "res": res})
    rows.sort(key=lambda r: (r["date"], r["fixture_id"]))
    return rows


def fingerprint(rows: list[dict]) -> str:
    h = hashlib.sha256()
    for r in rows:
        h.update(f"{r['fixture_id']}|{r['H']}|{r['D']}|{r['A']}|{r['res']};".encode())
    return h.hexdigest()


def _boot_ci(x: np.ndarray, seed: int, n: int = 2000) -> tuple[float, float]:
    if len(x) == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    means = rng.choice(x, size=(n, len(x)), replace=True).mean(axis=1) if len(x) * n <= 4_000_000 else np.array([rng.choice(x, len(x)).mean() for _ in range(n)])
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def draw_bands(session: Session, p: dict) -> dict:
    """BS-012. Does backing the draw at the closing price earn anything in any pre-declared price band, out of sample?"""
    rows = closing_1x2(session)
    split = date.fromisoformat(p["split_date"])
    edges = p["edges"]
    out = {"bands": [], "n_total": len(rows), "split_date": p["split_date"], "data_through": str(rows[-1]["date"]) if rows else None}
    for lo, hi in zip(edges[:-1], edges[1:]):
        b = {"band": f"{lo:.2f}-{hi:.2f}"}
        for name, sel in (("discovery", [r for r in rows if r["date"] < split]), ("holdout", [r for r in rows if r["date"] >= split])):
            s = [r for r in sel if lo <= r["D"] < hi]
            if not s:
                b[name] = {"n": 0}
                continue
            profit = np.array([(r["D"] - 1.0) if r["res"] == "D" else -1.0 for r in s])
            implied = np.array([devig([r["H"], r["D"], r["A"]], "proportional")[1] for r in s])
            lo_ci, hi_ci = _boot_ci(profit, p["seed"])
            b[name] = {"n": len(s), "draw_rate": round(float(np.mean([r["res"] == "D" for r in s])), 4), "market_implied_draw": round(float(implied.mean()), 4),
                       "roi_flat_1u": round(float(profit.mean()), 4), "roi_ci95": [round(lo_ci, 4), round(hi_ci, 4)]}
        out["bands"].append(b)
    return out


def draw_bands_verdict(res: dict, p: dict) -> str:
    """Pre-stated rule: SUPPORTED only if, in a declared band, the holdout ROI 95% interval lies wholly above zero with at least
    min_band_n matches AND the discovery ROI is also positive. Otherwise NOT_SUPPORTED (or INCONCLUSIVE when holdouts are too small)."""
    small = 0
    for b in res["bands"]:
        h = b.get("holdout", {})
        if h.get("n", 0) < p["min_band_n"]:
            small += 1
            continue
        if h["roi_ci95"][0] > 0 and b.get("discovery", {}).get("roi_flat_1u", -1) > 0:
            return "SUPPORTED"
    return "INCONCLUSIVE" if small == len(res["bands"]) else "NOT_SUPPORTED"


def closing_calibration(session: Session, p: dict) -> dict:
    """Is the closing market calibrated, and does it beat base rates? Reported per season-year so drift would show."""
    rows = closing_1x2(session)
    by = {}
    for r in rows:
        pr = devig([r["H"], r["D"], r["A"]], "proportional")
        y = {"H": 0, "D": 1, "A": 2}[r["res"]]
        by.setdefault(r["date"].year, []).append((pr, y))
    out = {"years": {}}
    for y, items in sorted(by.items()):
        ll = float(np.mean([-np.log(pr[k]) for pr, k in items]))
        base = np.bincount([k for _, k in items], minlength=3) / len(items)
        bl = float(np.mean([-np.log(base[k]) for _, k in items]))
        out["years"][str(y)] = {"n": len(items), "market_log_loss": round(ll, 4), "base_rate_log_loss": round(bl, 4)}
    return out


def calibration_verdict(res: dict, p: dict) -> str:
    ys = [v for v in res["years"].values() if v["n"] >= p["min_year_n"]]
    if not ys:
        return "INCONCLUSIVE"
    return "MARKET_BEATS_BASE_RATES" if all(v["market_log_loss"] < v["base_rate_log_loss"] for v in ys) else "MARKET_DOES_NOT_ALWAYS_BEAT_BASE_RATES"


SPECS: dict[str, tuple[Spec, Callable]] = {}


def _reg(spec: Spec, verdict: Callable):
    SPECS[spec.id] = (spec, verdict)


_reg(Spec("BS-012-draw-bands", "1", "Backing draws at the closing price earns a positive return in some price band (the 3.00-3.75 range attributed to the founder-supplied sources is one band here, not an assumption)",
          "SUPPORTED only if a band's holdout ROI 95% bootstrap interval is wholly above 0 with n>=min_band_n and discovery ROI is also >0; else NOT_SUPPORTED; INCONCLUSIVE when every holdout band is smaller than min_band_n.",
          {"edges": [1.0, 3.0, 3.75, 4.5, 100.0], "split_date": "2019-07-01", "seed": 20261212, "min_band_n": 300}, 3000, 7, draw_bands), draw_bands_verdict)
_reg(Spec("MKT-closing-calibration", "1", "The Pinnacle closing 1X2 market beats league base rates every year",
          "MARKET_BEATS_BASE_RATES if market log loss < base-rate log loss in every year with n>=min_year_n.",
          {"min_year_n": 200}, 1000, 7, closing_calibration), calibration_verdict)


def due(session: Session, spec: Spec, now: datetime) -> bool:
    last = session.execute(select(ExperimentRun).where(ExperimentRun.experiment_id == spec.id).order_by(ExperimentRun.finished_at.desc()).limit(1)).scalar()
    return last is None or (now - last.finished_at.replace(tzinfo=last.finished_at.tzinfo or timezone.utc)).days >= spec.cadence_days


def run_one(session: Session, spec: Spec, verdict_fn: Callable) -> ExperimentRun:
    t0 = datetime.now(timezone.utc)
    rows = closing_1x2(session)
    base = dict(experiment_id=spec.id, spec_version=spec.version, code_version=code_version(), params=spec.params, started_at=t0)
    try:
        if len(rows) < spec.min_rows:
            r = ExperimentRun(**base, status="insufficient_data", verdict="INCONCLUSIVE", n_rows=len(rows), data_fingerprint=fingerprint(rows), result=None,
                              note=f"{len(rows)} usable matches with closing prices; the pre-registered minimum is {spec.min_rows}. Not run.", finished_at=datetime.now(timezone.utc))
        else:
            res = spec.fn(session, spec.params)
            r = ExperimentRun(**base, status="completed", verdict=verdict_fn(res, spec.params), n_rows=len(rows), data_fingerprint=fingerprint(rows), result=res,
                              note=spec.rule, finished_at=datetime.now(timezone.utc))
    except Exception as e:  # noqa: BLE001  a failed run is recorded, never hidden
        r = ExperimentRun(**base, status="failed", verdict=None, n_rows=len(rows), data_fingerprint=None, result=None, note=f"{type(e).__name__}: {e}"[:500], finished_at=datetime.now(timezone.utc))
    session.add(r)
    session.flush()
    return r


def run_due(session: Session, only: list[str] | None = None, force: bool = False) -> list[dict]:
    now = datetime.now(timezone.utc)
    out = []
    for eid, (spec, vfn) in SPECS.items():
        if only and eid not in only:
            continue
        if not force and not due(session, spec, now):
            out.append({"experiment": eid, "skipped": "not due"})
            continue
        r = run_one(session, spec, vfn)
        out.append({"experiment": eid, "status": r.status, "verdict": r.verdict, "n": r.n_rows})
    return out


def summary(session: Session) -> dict:
    """For the health report: completed and pending experiments, from the run table (never hard-coded)."""
    now = datetime.now(timezone.utc)
    done, pending = [], []
    for eid, (spec, _) in SPECS.items():
        last = session.execute(select(ExperimentRun).where(ExperimentRun.experiment_id == eid).order_by(ExperimentRun.finished_at.desc()).limit(1)).scalar()
        if last is None:
            pending.append({"id": eid, "why": "never run"})
        else:
            done.append({"id": eid, "last_run": last.finished_at.isoformat(), "status": last.status, "verdict": last.verdict, "n": last.n_rows})
            if due(session, spec, now):
                pending.append({"id": eid, "why": "due again"})
    return {"registered": len(SPECS), "completed": done, "pending": pending}
