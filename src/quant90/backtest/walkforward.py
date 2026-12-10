"""Chronological walk-forward backtest against margin-adjusted bookmaker probabilities.

Protocol (fixed before looking at results, mirrors docs/05 and the Blacksmith pre-registration):
* Data: complete league seasons only (Football-Data.co.uk, 2012/13 onward). UCL has no prices.
* Refit every calendar month. A model is trained on rows dated strictly before the month starts
  and predicts that month only. `assert train.date.max() < test.date.min()` guards every block.
* Benchmark: Pinnacle closing 1X2, de-vigged with the power method. Pinnacle's pre-match
  snapshot is reported too, because a forecast made before kick-off cannot see the close.
* Comparison set: fixtures where every model and both benchmarks have a probability. Abstentions
  are counted and reported, never filled.
* Periods: discovery = test seasons up to 2018/19, holdout = 2019/20 onward.
* Paper-betting rule (no real money): stake 1 unit when model p * Pinnacle pre-match odds - 1 >= 0.05.
  ROI and closing-line value are reported with 95% cluster-bootstrap CIs by match date.
* p-values are corrected with Benjamini-Hochberg across every test in the run.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from datetime import datetime, time, timezone

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from quant90.core import ledger
from quant90.core import metrics as M
from quant90.core.provenance import utcnow
from quant90.models.baselines import BaseRates, EloLogit, elo_history
from quant90.models.data import load_matches, market_probs
from quant90.models.dixon_coles import DixonColes
from quant90.models.stacking import STACKS, stack
from quant90.storage.db import BacktestRun

LEAGUES = ("E0", "SP1", "D1", "I1", "F1")
HOLDOUT_FROM = "2019/20"
EDGE = 0.05


@dataclass
class Config:
    comps: tuple[str, ...] = LEAGUES
    first_season: str = "2012/13"
    test_from: str = "2014/15"
    test_to: str | None = None
    devig: str = "power"
    edge: float = EDGE
    write_ledger: bool = True
    bootstrap: int = 2000
    models: tuple[str, ...] = ("base_rates", "elo_logit", "poisson", "dixon_coles")
    stacking: bool = True
    extra: dict = field(default_factory=dict)


def make_models(names) -> list:
    reg = {"base_rates": BaseRates, "elo_logit": EloLogit, "poisson": lambda: DixonColes(fit_rho=False),
           "dixon_coles": DixonColes}
    return [reg[n]() for n in names]


def bh(pvals: list[float]) -> list[float]:
    p = np.asarray(pvals, float)
    if not len(p):
        return []
    order = np.argsort(p)
    ranked = p[order] * len(p) / (np.arange(len(p)) + 1)
    q = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty_like(q)
    out[order] = np.minimum(q, 1.0)
    return out.tolist()


def run_predictions(df: pd.DataFrame, cfg: Config) -> tuple[pd.DataFrame, dict[str, np.ndarray], list[dict]]:
    df = df[df.season >= cfg.first_season].reset_index(drop=True)
    df = pd.concat([df, elo_history(df)], axis=1)
    test_mask = (df.season >= cfg.test_from) & ((df.season <= cfg.test_to) if cfg.test_to else True)
    months = sorted(df.loc[test_mask, "date"].dt.to_period("M").unique())
    models = make_models(cfg.models)
    preds = {m.name: np.full((len(df), 3), np.nan) for m in models}
    blocks = []
    for mth in months:
        start = mth.start_time
        idx = np.flatnonzero(test_mask & (df.date.dt.to_period("M") == mth))
        train = df[df.date < start]
        test = df.iloc[idx]
        assert train.date.max() < test.date.min(), "leakage: training data overlaps the test block"
        for m in models:
            m.fit(train)
            preds[m.name][idx] = m.predict(test)
        blocks.append({"month": str(mth), "train_rows": len(train), "train_max_date": str(train.date.max().date()),
                       "test_rows": len(idx), "as_of": start})
    out = df[test_mask].copy()
    keep = np.flatnonzero(test_mask)
    preds = {k: v[keep] for k, v in preds.items()}
    preds["market_close"] = market_probs(out, "pin_close", cfg.devig)
    preds["market_pre"] = market_probs(out, "pin_pre", cfg.devig)
    if cfg.stacking:
        months_arr = out.date.dt.to_period("M").astype(str).to_numpy()
        preds.update(stack(preds, out.y.to_numpy(), months_arr))
    return out.reset_index(drop=True), preds, blocks


def _scores(P, y):
    return {"log_loss": M.log_loss(P, y), "brier": M.brier(P, y), "rps": M.rps(P, y)}


def evaluate(out: pd.DataFrame, preds: dict[str, np.ndarray], cfg: Config) -> dict:
    y = out.y.to_numpy()
    common = np.all([np.isfinite(P).all(axis=1) for P in preds.values()], axis=0)
    periods = {"all": np.ones(len(out), bool), "discovery": (out.season < HOLDOUT_FROM).to_numpy(),
               "holdout": (out.season >= HOLDOUT_FROM).to_numpy()}
    res = {"n_test_fixtures": int(len(out)), "n_common": int(common.sum()),
           "abstained": {k: int((~np.isfinite(P).all(axis=1)).sum()) for k, P in preds.items()},
           "accuracy": {}, "vs_market": {}, "calibration": {}, "paper_bets": {}, "per_competition": {}}
    tests = []
    dates = out.date.dt.date.astype(str).to_numpy()
    for per, pm in periods.items():
        sel = common & pm
        if sel.sum() == 0:
            continue
        res["accuracy"][per] = {k: {s: float(v.mean()) for s, v in _scores(P[sel], y[sel]).items()} | {"n": int(sel.sum())}
                                for k, P in preds.items()}
        mk = M.log_loss(preds["market_close"][sel], y[sel])
        res["vs_market"][per] = {}
        for k, P in preds.items():
            if k.startswith("market_close"):
                continue
            diff = M.log_loss(P[sel], y[sel]) - mk  # > 0 means the model is worse than the market
            b = M.cluster_bootstrap(diff, dates[sel], n=cfg.bootstrap)
            res["vs_market"][per][k] = {"log_loss_diff": b["mean"], "ci_low": b["ci_low"], "ci_high": b["ci_high"],
                                        "p": b["p_two_sided"], "model_beats_market": b["ci_high"] < 0,
                                        "market_beats_model": b["ci_low"] > 0}
            tests.append((f"vs_market/{per}/{k}", b["p_two_sided"]))
        # same-information benchmark: Pinnacle pre-match snapshot
        res.setdefault("vs_market_pre", {})[per] = {}
        mp = M.log_loss(preds["market_pre"][sel], y[sel])
        for k, P in preds.items():
            if k.startswith("market"):
                continue
            b = M.cluster_bootstrap(M.log_loss(P[sel], y[sel]) - mp, dates[sel], n=cfg.bootstrap)
            res["vs_market_pre"][per][k] = {"log_loss_diff": b["mean"], "ci_low": b["ci_low"], "ci_high": b["ci_high"],
                                            "p": b["p_two_sided"], "model_beats_market": b["ci_high"] < 0,
                                            "market_beats_model": b["ci_low"] > 0}
            tests.append((f"vs_market_pre/{per}/{k}", b["p_two_sided"]))
    sel = common
    for k, P in preds.items():
        res["calibration"][k] = {lab: M.ece(P[sel, j], (y[sel] == j).astype(int))[0] for j, lab in enumerate("HDA")}
    # paper bets on the Pinnacle pre-match snapshot, closing-line value against the de-vigged close
    O = out[["pin_pre_H", "pin_pre_D", "pin_pre_A"]].to_numpy(float)
    C = preds["market_close"]
    for k, P in preds.items():
        if k.startswith("market"):
            continue
        res["paper_bets"][k] = {}
        ev = P * O - 1
        for per, pm in periods.items():
            rows, cols = np.nonzero((ev >= cfg.edge) & (common & pm)[:, None])
            if len(rows) == 0:
                res["paper_bets"][k][per] = {"n_bets": 0}
                continue
            pnl = np.where(y[rows] == cols, O[rows, cols] - 1, -1.0)
            clv = O[rows, cols] * C[rows, cols] - 1  # expected return at the pre price under closing fair probs
            b = M.cluster_bootstrap(pnl, dates[rows], n=cfg.bootstrap)
            bc = M.cluster_bootstrap(clv, dates[rows], n=cfg.bootstrap)
            res["paper_bets"][k][per] = {"n_bets": int(len(rows)), "roi": b["mean"], "roi_ci": [b["ci_low"], b["ci_high"]],
                                         "roi_p": b["p_two_sided"], "hit_rate": float((y[rows] == cols).mean()),
                                         "avg_odds": float(O[rows, cols].mean()), "clv": bc["mean"],
                                         "clv_ci": [bc["ci_low"], bc["ci_high"]], "max_drawdown_units": M.max_drawdown(pnl)}
            if per != "all":
                tests.append((f"roi/{per}/{k}", b["p_two_sided"]))
    for comp, g in out[common].groupby("comp"):
        gi = g.index.to_numpy()
        res["per_competition"][comp] = {k: float(M.log_loss(P[gi], y[gi]).mean()) for k, P in preds.items()} | {"n": int(len(gi))}
    q = bh([p for _, p in tests])
    res["multiple_testing"] = [{"test": t, "p": p, "q_bh": qq, "significant_q05": qq < 0.05} for (t, p), qq in zip(tests, q)]
    return res


def write_ledger(session: Session, out: pd.DataFrame, preds: dict, blocks: list[dict], run_id: str, models) -> int:
    as_of = {}
    for b in blocks:
        as_of[b["month"]] = datetime.combine(b["as_of"].date(), time(0), tzinfo=timezone.utc)
    months = out.date.dt.to_period("M").astype(str).to_numpy()
    versions = {m.name: (m.version, m.family) for m in models}
    versions.update({"market_close": ("pinnacle_close_power", "market"), "market_pre": ("pinnacle_pre_power", "market")})
    versions.update({k: ("1", fam) for k, (_i, fam) in STACKS.items()})
    recs = []
    for k, P in preds.items():
        ver, fam = versions[k]
        ok = np.flatnonzero(np.isfinite(P).all(axis=1))
        for i in ok:
            for j, sel in enumerate("HDA"):
                recs.append(dict(fixture_id=out.fixture_id.iat[i], run_id=run_id, model_id=k, model_version=ver, family=fam,
                                 market_key="FT:1X2", selection=sel, probability=float(P[i, j]),
                                 as_of=as_of[months[i]], mode="backtest_replay"))
    return ledger.append(session, recs)


def code_version() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip() or None
    except Exception:
        return None


def run_backtest(session: Session, cfg: Config | None = None, df: pd.DataFrame | None = None) -> dict:
    cfg = cfg or Config()
    df = load_matches(session, cfg.comps) if df is None else df
    out, preds, blocks = run_predictions(df, cfg)
    summary = evaluate(out, preds, cfg)
    run = BacktestRun(created_at=utcnow(), config={k: (list(v) if isinstance(v, tuple) else v) for k, v in cfg.__dict__.items()},
                      summary=summary, code_version=code_version())
    session.add(run)
    session.flush()
    if cfg.write_ledger:
        summary["ledger_rows"] = write_ledger(session, out, preds, blocks, run.id, make_models(cfg.models))
        run.summary = dict(summary)
    summary["run_id"] = run.id
    summary["blocks"] = len(blocks)
    session.commit()
    return summary
