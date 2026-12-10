"""Performance tracker computed from the permanent record (published_pick + current settlement).

All figures are hypothetical: one unit staked per selection at the originally observed odds. Losing and
void selections are included. No edge is claimed unless the sample is large and the interval excludes zero;
even then the text says independent validation is still required.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from quant90.core.metrics import cluster_bootstrap, max_drawdown
from quant90.services.publishing import current_settlement
from quant90.storage.commercial import PickSettlement, PublishedPick

MIN_SETTLED_FOR_CLAIM = 300


def _rows(session: Session, include_demo: bool) -> list[dict]:
    q = select(PublishedPick).where(PublishedPick.kind.in_(["pick", "parlay"])).order_by(PublishedPick.published_at)
    if not include_demo:
        q = q.where(PublishedPick.is_demo.is_(False))
    latest = {}
    for s in session.execute(select(PickSettlement).order_by(PickSettlement.seq)).scalars():
        latest[s.pick_id] = s
    out = []
    for p in session.execute(q).scalars():
        s = latest.get(p.id)
        out.append({"pick": p, "settlement": s})
    return out


def _stake(r: dict) -> float:
    return float(r["pick"].snapshot.get("units") or 1.0)


def _day(r: dict) -> date:
    p = r["pick"]
    return p.event_date or p.published_at.date()


def summarize(rows: list[dict]) -> dict:
    """Accounting conventions (also documented in docs/19):
    * stake = the entry's hypothetical units; profit_units on a settlement is per 1 unit and is scaled by the stake;
    * settled units = sum of stakes of settled selections that are not void; pushes count as settled with 0 profit;
    * net units = sum of stake * per-unit profit; ROI = net units / settled units;
    * win rate = (won + 0.5 half-won) / (won + lost + half-won + half-lost); pushes and voids are excluded;
    * max drawdown = largest peak-to-trough fall of the cumulative-units curve in publication order."""
    settled = [r for r in rows if r["settlement"] and r["settlement"].outcome != "void"]
    pnl = np.array([r["settlement"].profit_units * _stake(r) for r in settled]) if settled else np.array([])
    staked = float(sum(_stake(r) for r in settled))
    outcomes = [r["settlement"].outcome for r in settled]
    c = {k: outcomes.count(k) for k in ("win", "half_win", "push", "half_loss", "loss")}
    wins, losses = c["win"] + c["half_win"], c["loss"] + c["half_loss"]
    denom = c["win"] + c["loss"] + c["half_win"] + c["half_loss"]
    clv = []
    for r in settled:
        s = r["settlement"]
        if s.closing_odds and r["pick"].observed_odds:
            clv.append(r["pick"].observed_odds / s.closing_odds - 1)
    return {"published": len(rows), "settled": len(settled), "pending": sum(1 for r in rows if r["settlement"] is None),
            "void": sum(1 for r in rows if r["settlement"] and r["settlement"].outcome == "void"),
            "wins": wins, "losses": losses, "pushes": c["push"], "won": c["win"], "half_won": c["half_win"],
            "lost": c["loss"], "half_lost": c["half_loss"],
            "hit_rate": wins / (wins + losses) if wins + losses else None,
            "win_rate": (c["win"] + 0.5 * c["half_win"]) / denom if denom else None,
            "settled_units": staked, "units_profit": float(pnl.sum()) if len(pnl) else 0.0,
            "roi": float(pnl.sum() / staked) if staked else None,
            "max_drawdown_units": max_drawdown(pnl) if len(pnl) else 0.0,
            "closing_line_comparison": {"n": len(clv), "mean_price_vs_close": float(np.mean(clv)) if clv else None,
                                        "note": "positive = observed price was higher than the closing price; "
                                                "only for single moneyline picks with a stored closing line"}}


def _periods(rows: list[dict]) -> dict:
    """Daily, weekly (Monday start) and monthly buckets by event date (UTC), settled selections only."""
    def bucket(keyfn):
        g: dict[str, list] = {}
        for r in rows:
            if r["settlement"] and r["settlement"].outcome != "void":
                g.setdefault(keyfn(_day(r)), []).append(r)
        out = []
        for k in sorted(g):
            sm = summarize(g[k])
            out.append({"period": k, "settled": sm["settled"], "won": sm["wins"], "lost": sm["losses"],
                        "units": round(sm["units_profit"], 4), "staked": sm["settled_units"],
                        "roi": sm["roi"]})
        return out
    return {"daily": bucket(lambda d: d.isoformat()),
            "weekly": bucket(lambda d: (d - timedelta(days=d.weekday())).isoformat()),
            "monthly": bucket(lambda d: d.strftime("%Y-%m"))}


def tracker(session: Session, include_demo: bool = False) -> dict:
    rows = _rows(session, include_demo)
    overall = summarize(rows)
    settled = [r for r in rows if r["settlement"] and r["settlement"].outcome != "void"]
    ci = None
    if len(settled) >= 30:
        v = np.array([r["settlement"].profit_units * _stake(r) / _stake(r) for r in settled])  # per-unit returns
        cl = np.array([str(_day(r)) for r in settled])
        b = cluster_bootstrap(v, cl, n=2000)
        ci = [b["ci_low"], b["ci_high"]]
    allowed = len(settled) >= MIN_SETTLED_FOR_CLAIM and ci is not None and ci[0] > 0
    by = {}
    for key, fn in (("sport", lambda r: r["pick"].sport), ("market", lambda r: r["pick"].market or r["pick"].kind),
                    ("kind", lambda r: "parlay" if r["pick"].kind == "parlay" else "single")):
        groups: dict[str, list] = {}
        for r in rows:
            groups.setdefault(fn(r), []).append(r)
        by[key] = {k: summarize(v) for k, v in sorted(groups.items())}
    curve, run = [], 0.0
    for r in settled:
        run += r["settlement"].profit_units * _stake(r)
        curve.append({"t": r["pick"].published_at.isoformat(), "units": round(run, 4)})
    return {"overall": overall, "roi_interval_95": ci, "by_sport": by["sport"], "by_market": by["market"],
            "by_kind": by["kind"], "periods": _periods(rows), "equity_curve": curve,
            "validation": {"min_settled_for_any_claim": MIN_SETTLED_FOR_CLAIM, "settled": len(settled),
                           "edge_claim_permitted": allowed,
                           "statement": ("The sample is below the minimum needed to say anything about an edge. "
                                         "These are the raw results of every published selection."
                                         if not allowed else
                                         "The interval excludes zero on this sample. Independent out-of-sample validation is "
                                         "still required before any edge is advertised.")},
            "basis": "Hypothetical units at the originally observed odds. Not a record of real wagers. "
                     "Losing, void and unsettled selections are included.",
            "includes_demo": include_demo}


def pick_view(session: Session, p: PublishedPick, detail: bool) -> dict:
    from quant90.services.publishing import pick_status
    s = current_settlement(session, p.id)
    sn = p.snapshot
    base = {"id": p.id, "seq": p.seq, "kind": p.kind, "tier": p.tier, "sport": p.sport, "competition": p.competition,
            "event_name": p.event_name, "start_time": p.start_time, "event_date": p.event_date.isoformat() if p.event_date else None,
            "published_at": p.published_at.isoformat(), "is_demo": p.is_demo, "market": p.market,
            "title": sn.get("title"), "units": float(sn.get("units") or 1.0), "odds": sn.get("observed_odds"),
            "status": pick_status(session, p),
            "settlement": {"outcome": s.outcome, "profit_units": s.profit_units,
                           "net_units": round(s.profit_units * float(sn.get("units") or 1.0), 4),
                           "settled_at": s.settled_at.isoformat(), "closing_odds": s.closing_odds,
                           "corrected": s.supersedes_id is not None, "settled_by": "auto" if s.settled_by == "auto" else "admin"}
            if s else {"outcome": "pending"}}
    if detail:
        base |= {"observed": {"selection": sn["selection"], "line": sn["line"], "odds": sn["observed_odds"],
                              "odds_source": sn["odds_source"], "odds_captured_at": sn["odds_captured_at"],
                              "legs": sn["legs"], "stats": sn["stats"]},
                 "model_estimate": sn["model"], "rationale": sn["rationale"], "sources": sn["sources"],
                 "validation_note": sn["validation_note"], "record_hash": p.hash,
                 "result_detail": s.result_detail if s else None}
    return base
