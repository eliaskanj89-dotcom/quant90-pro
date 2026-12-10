"""Markdown reports built only from stored results. Facts, estimates and interpretation are
kept in separate sections; nothing is added that the stored run does not contain."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from quant90.storage.db import BacktestRun

DISCLAIMER = ("Research and paper-testing only. No wagers were placed and no money was involved. "
              "Past performance in a backtest does not predict future results.")


def latest_run(session: Session, run_id: str | None = None) -> BacktestRun | None:
    q = select(BacktestRun)
    q = q.where(BacktestRun.id == run_id) if run_id else q.order_by(BacktestRun.created_at.desc()).limit(1)
    return session.execute(q).scalar()


def _f(x, nd=4):
    return f"{x:.{nd}f}" if isinstance(x, (int, float)) else str(x)


def backtest_markdown(run: BacktestRun) -> str:
    s, c = run.summary, run.config
    L = [f"# Backtest report `{run.id}`", "", f"> {DISCLAIMER}", "",
         f"Created {run.created_at:%Y-%m-%d %H:%M} UTC · code `{(run.code_version or 'unknown')[:10]}` · "
         f"competitions {', '.join(c['comps'])} · test seasons from {c['test_from']} · de-vig `{c['devig']}`", "",
         "## Facts (computed)", "",
         f"* Test fixtures: {s['n_test_fixtures']}; compared on the {s['n_common']} where every model and both "
         "Pinnacle benchmarks had a probability.",
         "* Abstentions (no probability, never filled): " + ", ".join(f"{k} {v}" for k, v in s["abstained"].items()), ""]
    for per, acc in s["accuracy"].items():
        L += [f"### Accuracy: {per} (n = {next(iter(acc.values()))['n']})", "",
              "| model | log loss | Brier | RPS |", "|---|---|---|---|"]
        for k, v in sorted(acc.items(), key=lambda kv: kv[1]["log_loss"]):
            L.append(f"| {k} | {_f(v['log_loss'])} | {_f(v['brier'])} | {_f(v['rps'])} |")
        L.append("")
    L += ["### Log loss minus Pinnacle closing (positive = worse than the market), 95% CI", "",
          "| period | model | diff | CI | verdict |", "|---|---|---|---|---|"]
    for per, d in s["vs_market"].items():
        for k, v in d.items():
            verdict = "beats market" if v["model_beats_market"] else ("market better" if v["market_beats_model"] else "no clear difference")
            L.append(f"| {per} | {k} | {_f(v['log_loss_diff'])} | [{_f(v['ci_low'])}, {_f(v['ci_high'])}] | {verdict} |")
    if s.get("vs_market_pre"):
        L += ["", "### Log loss minus Pinnacle pre-match snapshot (same information time as the models), 95% CI", "",
              "| period | model | diff | CI | verdict |", "|---|---|---|---|---|"]
        for per, d in s["vs_market_pre"].items():
            for k, v in d.items():
                verdict = "beats market" if v["model_beats_market"] else ("market better" if v["market_beats_model"] else "no clear difference")
                L.append(f"| {per} | {k} | {_f(v['log_loss_diff'])} | [{_f(v['ci_low'])}, {_f(v['ci_high'])}] | {verdict} |")
    L += ["", f"### Paper bets (stake 1 when p × Pinnacle pre-match odds − 1 ≥ {c['edge']})", "",
          "| model | period | bets | ROI | ROI CI | hit rate | CLV |", "|---|---|---|---|---|---|---|"]
    for k, d in s["paper_bets"].items():
        for per, v in d.items():
            if v.get("n_bets"):
                L.append(f"| {k} | {per} | {v['n_bets']} | {v['roi']:+.1%} | [{v['roi_ci'][0]:+.1%}, {v['roi_ci'][1]:+.1%}] | "
                         f"{v['hit_rate']:.1%} | {v['clv']:+.1%} |")
    L += ["", "### Calibration (ECE per outcome, 10 quantile bins)", "", "| model | H | D | A |", "|---|---|---|---|"]
    for k, v in s["calibration"].items():
        L.append(f"| {k} | {_f(v['H'])} | {_f(v['D'])} | {_f(v['A'])} |")
    sig = [t for t in s.get("multiple_testing", []) if t["significant_q05"]]
    L += ["", f"Multiple testing: {len(s.get('multiple_testing', []))} tests, Benjamini–Hochberg; {len(sig)} with q < 0.05.", ""]
    # interpretation, derived mechanically from the numbers above
    L += ["## Interpretation", ""]
    allp = s["vs_market"].get("holdout") or s["vs_market"].get("all", {})
    worse = [k for k, v in allp.items() if v["market_beats_model"] and not k.startswith("market")]
    better = [k for k, v in allp.items() if v["model_beats_market"] and not k.startswith("market")]
    if worse:
        L.append(f"* In the holdout period the Pinnacle closing line was more accurate than: {', '.join(worse)}. "
                 "These models do not beat the market benchmark.")
    if better:
        L.append(f"* Beat the market in the holdout period: {', '.join(better)}. Treat as a hypothesis until it repeats on new data.")
    neg = [f"{k} ({v['holdout']['roi']:+.1%})" for k, v in s["paper_bets"].items()
           if v.get("holdout", {}).get("n_bets") and v["holdout"]["roi_ci"][1] < 0]
    if neg:
        L.append(f"* Disagreeing with the market produced losing paper bets with CIs entirely below zero: {', '.join(neg)}. "
                 "Disagreement with bookmakers is not evidence of value here.")
    L.append("* A backtest on historical prices cannot show what prices were actually available or for what stake.")
    return "\n".join(L) + "\n"
