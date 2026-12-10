"""Data coverage matrix: competition x season x data type, computed from the database.

Historical availability and live availability are reported separately. A cell is
'full' (>= 95% of fixtures), 'partial' (> 0) or 'none'. Splits come from splits_coverage and are
'missing' unless a licensed provider has delivered data. No live source is active in the MVP, so
every live column reads 'not_configured' until a paid provider is approved, configured and tested.
"""
from __future__ import annotations

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

FULL = 0.95

_FIXTURES = """
SELECT f.competition_id AS comp, s.label AS season, COUNT(*) AS fixtures,
       MIN(f.match_date) AS first_date, MAX(f.match_date) AS last_date,
       SUM(f.fthg IS NOT NULL) AS results, SUM(f.hthg IS NOT NULL) AS half_time,
       SUM(f.referee IS NOT NULL) AS referee,
       GROUP_CONCAT(DISTINCT f.result_source_id) AS result_sources
FROM fixture f JOIN season s ON s.id = f.season_id
WHERE f.is_demo = 0
GROUP BY 1, 2
"""
_STATS = """
SELECT f.competition_id AS comp, s.label AS season,
       COUNT(DISTINCT CASE WHEN t.shots IS NOT NULL THEN f.id END) AS match_stats,
       COUNT(DISTINCT CASE WHEN t.xg IS NOT NULL THEN f.id END) AS xg
FROM fixture f JOIN season s ON s.id = f.season_id JOIN team_match_stats t ON t.fixture_id = f.id
GROUP BY 1, 2
"""
_LINEUPS = """
SELECT f.competition_id AS comp, s.label AS season, COUNT(DISTINCT f.id) AS lineups
FROM fixture f JOIN season s ON s.id = f.season_id JOIN lineup l ON l.fixture_id = f.id
GROUP BY 1, 2
"""
_PRICES = """
SELECT f.competition_id AS comp, s.label AS season, p.bookmaker_id AS bm, p.phase AS phase,
       CASE WHEN p.market_key LIKE 'FT:AH:%' THEN 'FT:AH' ELSE p.market_key END AS market,
       COUNT(DISTINCT f.id) AS n
FROM price_observation p JOIN fixture f ON f.id = p.fixture_id JOIN season s ON s.id = f.season_id
GROUP BY 1, 2, 3, 4, 5
"""
_SPLITS = "SELECT competition_id AS comp, season_label AS season, status AS splits FROM splits_coverage"

PRICE_COLUMNS = [
    ("pinnacle", "FT:1X2", "closing"), ("pinnacle", "FT:1X2", "pre_match_snapshot"),
    ("bet365", "FT:1X2", "closing"), ("market_avg", "FT:1X2", "closing"),
    ("pinnacle", "FT:TOTAL:2.5", "closing"), ("market_avg", "FT:AH", "pre_match_snapshot"),
    ("pinnacle", "FT:AH", "closing"),
]


def _q(session: Session, sql: str) -> pd.DataFrame:
    sql = sql if session.bind.dialect.name == "sqlite" else sql.replace("GROUP_CONCAT(DISTINCT f.result_source_id)",
                                                                         "STRING_AGG(DISTINCT f.result_source_id, ',')")
    return pd.DataFrame(session.execute(text(sql)).mappings().all())


def coverage_counts(session: Session) -> pd.DataFrame:
    base = _q(session, _FIXTURES)
    if base.empty:
        return base
    for extra in (_STATS, _LINEUPS):
        df = _q(session, extra)
        base = base.merge(df, on=["comp", "season"], how="left") if not df.empty else base
    prices = _q(session, _PRICES)
    for bm, market, phase in PRICE_COLUMNS:
        col = f"odds:{bm}:{market}:{phase}"
        if prices.empty:
            base[col] = 0
            continue
        sub = prices[(prices.bm == bm) & (prices.market == market) & (prices.phase == phase)][["comp", "season", "n"]]
        base = base.merge(sub.rename(columns={"n": col}), on=["comp", "season"], how="left")
    splits = _q(session, _SPLITS)
    base = base.merge(splits, on=["comp", "season"], how="left") if not splits.empty else base.assign(splits="missing")
    base["splits"] = base["splits"].fillna("missing")
    for c in ("match_stats", "xg", "lineups"):
        if c not in base:
            base[c] = 0
    base = base.fillna({c: 0 for c in base.columns if c not in ("splits", "result_sources")})
    base["live_scores"] = "not_configured"
    base["live_odds"] = "not_configured"
    return base.sort_values(["comp", "season"]).reset_index(drop=True)


def status(n: float, total: float) -> str:
    if total <= 0 or n <= 0:
        return "none"
    return "full" if n / total >= FULL else "partial"


def coverage_matrix(session: Session) -> pd.DataFrame:
    """Same rows as coverage_counts, with each data-type cell as full/partial/none."""
    c = coverage_counts(session)
    if c.empty:
        return c
    out = c[["comp", "season", "fixtures", "first_date", "last_date", "result_sources"]].copy()
    for col in c.columns:
        if col in out.columns or col in ("splits", "live_scores", "live_odds"):
            continue
        out[col] = [status(n, t) for n, t in zip(c[col], c["fixtures"])]
    out["splits"] = c["splits"]
    out["live_scores"] = c["live_scores"]
    out["live_odds"] = c["live_odds"]
    return out


def coverage_summary(session: Session) -> pd.DataFrame:
    """One row per competition: seasons and first/last season available for each data type."""
    c = coverage_counts(session)
    rows = []
    for comp, g in c.groupby("comp"):
        row = {"comp": comp, "seasons": len(g), "fixtures": int(g.fixtures.sum()),
               "first_season": g.season.min(), "last_season": g.season.max()}
        for col in [x for x in c.columns if x == "results" or x in ("half_time", "referee", "match_stats", "xg", "lineups")
                    or x.startswith("odds:")]:
            have = g[g[col] > 0]
            row[col] = f"{have.season.min()}–{have.season.max()} ({len(have)} seasons)" if len(have) else "none"
        row["splits"] = "missing" if (g.splits == "missing").all() else ",".join(sorted(set(g.splits)))
        row["live"] = "not_configured"
        rows.append(row)
    return pd.DataFrame(rows)
