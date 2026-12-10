"""Blacksmith claims laboratory: deterministic tests of pre-registered hypotheses.

Paper testing only. Reads Football-Data.co.uk CSVs listed in data/MANIFEST.csv,
verifies their SHA-256, and writes results to results/.
Run:  python -I src/lab.py <lab_dir>
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import brentq

SEED = 20261209
N_BOOT = 2000
DISCOVERY = ("1213", "1314", "1415", "1516", "1617", "1718", "1819")
LEAGUES = {"E0": "Premier League", "SP1": "La Liga", "D1": "Bundesliga",
           "I1": "Serie A", "F1": "Ligue 1", "G1": "Greek Super League"}
TOP5 = ("E0", "SP1", "D1", "I1", "F1")
P_BINS = [0.0, 0.20, 0.33, 0.50, 0.65, 1.01]
P_LABELS = ["<0.20", "0.20-0.33", "0.33-0.50", "0.50-0.65", ">=0.65"]


# ---------------------------------------------------------------- odds maths
def devig_proportional(odds: np.ndarray) -> np.ndarray:
    inv = 1.0 / odds
    return inv / inv.sum(axis=-1, keepdims=True)


def devig_power(odds: np.ndarray) -> np.ndarray:
    """Power method: p_i = (1/o_i)^k with k chosen so the p_i sum to 1 (per row)."""
    odds = np.atleast_2d(odds).astype(float)
    out = np.empty_like(odds)
    for i, row in enumerate(odds):
        inv = 1.0 / row
        if inv.sum() <= 1.0:  # no margin (or negative): fall back to proportional
            out[i] = inv / inv.sum()
            continue
        k = brentq(lambda k: (inv ** k).sum() - 1.0, 1.0, 50.0)
        out[i] = inv ** k
    return out


def overround(odds: np.ndarray) -> np.ndarray:
    return (1.0 / odds).sum(axis=-1) - 1.0


# ---------------------------------------------------------------- stats helpers
def boot_ci(values: np.ndarray, clusters: np.ndarray, stat=np.mean, n=N_BOOT, seed=SEED):
    """Cluster bootstrap (clusters = match dates). Returns (point, lo, hi)."""
    values = np.asarray(values, float)
    point = float(stat(values))
    rng = np.random.default_rng(seed)
    codes, uniq = pd.factorize(clusters)
    idx_by = [np.flatnonzero(codes == c) for c in range(len(uniq))]
    res = np.empty(n)
    for b in range(n):
        pick = rng.integers(0, len(idx_by), len(idx_by))
        res[b] = stat(values[np.concatenate([idx_by[j] for j in pick])])
    lo, hi = np.percentile(res, [2.5, 97.5])
    p_two = 2 * min((res <= 0).mean(), (res >= 0).mean())
    return point, float(lo), float(hi), float(min(1.0, max(p_two, 1.0 / n)))


def boot_ci_pair(a: np.ndarray, b: np.ndarray, ca: np.ndarray, cb: np.ndarray, seed=SEED):
    """Difference of means between two groups, each bootstrapped by its own clusters."""
    rng = np.random.default_rng(seed)
    def prep(v, c):
        codes, uniq = pd.factorize(c)
        return [v[codes == k] for k in range(len(uniq))]
    ga, gb = prep(np.asarray(a, float), ca), prep(np.asarray(b, float), cb)
    res = np.empty(N_BOOT)
    for i in range(N_BOOT):
        xa = np.concatenate([ga[j] for j in rng.integers(0, len(ga), len(ga))])
        xb = np.concatenate([gb[j] for j in rng.integers(0, len(gb), len(gb))])
        res[i] = xa.mean() - xb.mean()
    point = float(np.mean(a) - np.mean(b))
    lo, hi = np.percentile(res, [2.5, 97.5])
    p_two = 2 * min((res <= 0).mean(), (res >= 0).mean())
    return point, float(lo), float(hi), float(min(1.0, max(p_two, 1.0 / N_BOOT)))


def logit(p):
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return np.log(p / (1 - p))


def logistic_fit(X: np.ndarray, y: np.ndarray, iters: int = 50):
    """Unpenalised logistic regression by Newton-Raphson. X must include an intercept column.
    Returns (beta, standard errors)."""
    beta = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ beta))
        W = p * (1 - p)
        H = X.T @ (X * W[:, None])
        step = np.linalg.solve(H, X.T @ (y - p))
        beta += step
        if np.abs(step).max() < 1e-10:
            break
    p = 1 / (1 + np.exp(-X @ beta))
    H = X.T @ (X * (p * (1 - p))[:, None])
    se = np.sqrt(np.diag(np.linalg.inv(H)))
    return beta, se


def log_loss_rows(P: np.ndarray, y_idx: np.ndarray) -> np.ndarray:
    return -np.log(np.clip(P[np.arange(len(y_idx)), y_idx], 1e-12, 1))


def multinomial_fit_predict(Xtr, ytr, Xte):
    from sklearn.linear_model import LogisticRegression
    m = LogisticRegression(C=1e6, max_iter=5000)  # effectively unpenalised
    m.fit(Xtr, ytr)
    P = m.predict_proba(Xte)
    order = np.argsort(m.classes_)
    return P[:, order]


def bh(pvals: dict[str, float], q: float = 0.05) -> dict[str, dict]:
    keys = sorted(pvals, key=pvals.get)
    m = len(keys)
    out, max_k = {}, 0
    for rank, k in enumerate(keys, 1):
        if pvals[k] <= rank / m * q:
            max_k = rank
    for rank, k in enumerate(keys, 1):
        adj = min(1.0, min(pvals[kk] * m / r for r, kk in enumerate(keys, 1) if r >= rank))
        out[k] = {"p": pvals[k], "p_bh": adj, "significant": rank <= max_k}
    return out


# ---------------------------------------------------------------- data
def load(lab: Path) -> pd.DataFrame:
    manifest = list(csv.DictReader(open(lab / "data" / "MANIFEST.csv")))
    frames = []
    for row in manifest:
        f = lab / "data" / "raw" / row["file"]
        digest = hashlib.sha256(f.read_bytes()).hexdigest()
        if digest != row["sha256"]:
            raise RuntimeError(f"checksum mismatch for {f.name}")
        df = pd.read_csv(f, encoding="latin-1", on_bad_lines="skip")
        df = df.dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"])
        div, season = f.stem.split("_")
        df["league"], df["season"] = div, season
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    df["date"] = pd.to_datetime(df["Date"], dayfirst=True, format="mixed")
    df = df.sort_values(["date", "league", "HomeTeam"]).reset_index(drop=True)
    df["period"] = np.where(df["season"].isin(DISCOVERY), "discovery", "holdout")
    df["y"] = df["FTR"].map({"H": 0, "D": 1, "A": 2})
    for c in ["PSCH", "PSCD", "PSCA", "PSH", "PSD", "PSA", "B365H", "B365D", "B365A",
              "HTHG", "HTAG", "FTHG", "FTAG"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    ok = df[["PSCH", "PSCD", "PSCA"]].gt(1.0).all(axis=1)
    df = df[ok & df["y"].notna()].copy()
    df["y"] = df["y"].astype(int)
    P = devig_power(df[["PSCH", "PSCD", "PSCA"]].to_numpy())
    df[["pH", "pD", "pA"]] = P
    df["or_pin"] = overround(df[["PSCH", "PSCD", "PSCA"]].to_numpy())
    b = df[["B365H", "B365D", "B365A"]].gt(1.0).all(axis=1)
    df["or_b365"] = np.where(b, overround(df[["B365H", "B365D", "B365A"]].fillna(2).to_numpy()), np.nan)
    df["mid"] = np.arange(len(df))
    return df.reset_index(drop=True)


def long_format(df: pd.DataFrame) -> pd.DataFrame:
    """One row per selection (home, draw, away)."""
    parts = []
    for k, (side, po, pb, pp, pop) in enumerate([("H", "PSCH", "B365H", "pH", "PSH"),
                                                 ("D", "PSCD", "B365D", "pD", "PSD"),
                                                 ("A", "PSCA", "B365A", "pA", "PSA")]):
        t = df[["mid", "date", "league", "season", "period", "y"]].copy()
        t["side"], t["odds"], t["odds_b365"], t["p"], t["odds_open"] = side, df[po], df[pb], df[pp], df[pop]
        t["win"] = (df["y"] == k).astype(int)
        parts.append(t)
    L = pd.concat(parts, ignore_index=True)
    L["ret"] = np.where(L["win"] == 1, L["odds"] - 1, -1.0)
    L["ret_b365"] = np.where(L["odds_b365"] > 1, np.where(L["win"] == 1, L["odds_b365"] - 1, -1.0), np.nan)
    L["pbin"] = pd.cut(L["p"], P_BINS, labels=P_LABELS, right=False)
    return L


# ---------------------------------------------------------------- features (strictly prior data)
def add_h2h(df: pd.DataFrame, window_days: int = 730, max_meet: int = 3) -> pd.DataFrame:
    """H2H score from the home side's view: wins minus losses in up to `max_meet` previous
    league meetings within `window_days`, using only matches dated strictly before."""
    hist: dict[tuple, list] = {}
    score, n = np.zeros(len(df)), np.zeros(len(df), int)
    for i, r in enumerate(df.itertuples()):
        key = (r.league, frozenset((r.HomeTeam, r.AwayTeam)))
        prev = [m for m in hist.get(key, []) if (r.date - m[0]).days <= window_days and m[0] < r.date][-max_meet:]
        s = 0
        for d, winner in prev:
            s += 1 if winner == r.HomeTeam else (-1 if winner == r.AwayTeam else 0)
        score[i], n[i] = s, len(prev)
        winner = r.HomeTeam if r.y == 0 else (r.AwayTeam if r.y == 2 else None)
        hist.setdefault(key, []).append((r.date, winner))
    df = df.copy()
    df["h2h_home"], df["h2h_n"] = score, n
    return df


def add_form(df: pd.DataFrame, windows=(5, 10, 20)) -> pd.DataFrame:
    """Venue-specific points per game over the last N home (for home side) / away (for away side)
    matches in the same league, strictly before the match date."""
    home_hist: dict[tuple, list] = {}
    away_hist: dict[tuple, list] = {}
    cols = {f"ppg_h{w}": np.full(len(df), np.nan) for w in windows}
    cols.update({f"ppg_a{w}": np.full(len(df), np.nan) for w in windows})
    pending: list = []
    last_date = None
    for i, r in enumerate(df.itertuples()):
        if last_date is not None and r.date != last_date:  # commit same-day results only after the day
            for (h, a, lg, ph, pa) in pending:
                home_hist.setdefault((lg, h), []).append(ph)
                away_hist.setdefault((lg, a), []).append(pa)
            pending = []
        last_date = r.date
        hh = home_hist.get((r.league, r.HomeTeam), [])
        ah = away_hist.get((r.league, r.AwayTeam), [])
        for w in windows:
            if len(hh) >= w:
                cols[f"ppg_h{w}"][i] = np.mean(hh[-w:])
            if len(ah) >= w:
                cols[f"ppg_a{w}"][i] = np.mean(ah[-w:])
        ph = 3 if r.y == 0 else (1 if r.y == 1 else 0)
        pa = 3 if r.y == 2 else (1 if r.y == 1 else 0)
        pending.append((r.HomeTeam, r.AwayTeam, r.league, ph, pa))
    df = df.copy()
    for k, v in cols.items():
        df[k] = v
    return df


def add_elo(df: pd.DataFrame, k: float = 20.0, new_team: float = 1400.0) -> pd.DataFrame:
    """Pre-match Elo difference (home minus away), updated only after each match."""
    ratings: dict[tuple, float] = {}
    diff = np.zeros(len(df))
    for i, r in enumerate(df.itertuples()):
        rh = ratings.get((r.league, r.HomeTeam), new_team)
        ra = ratings.get((r.league, r.AwayTeam), new_team)
        diff[i] = rh - ra
        exp_h = 1 / (1 + 10 ** (-(rh - ra) / 400))
        s = 1.0 if r.y == 0 else (0.5 if r.y == 1 else 0.0)
        gd = abs(r.FTHG - r.FTAG)
        mult = 1.0 if gd <= 1 else (1.5 if gd == 2 else (11 + gd) / 8)
        delta = k * mult * (s - exp_h)
        ratings[(r.league, r.HomeTeam)] = rh + delta
        ratings[(r.league, r.AwayTeam)] = ra - delta
    df = df.copy()
    df["elo_diff"] = diff
    return df


def prev_season_top3(df: pd.DataFrame) -> dict[tuple, set]:
    out = {}
    for (lg, season), g in df.groupby(["league", "season"]):
        pts: dict[str, int] = {}
        for r in g.itertuples():
            pts[r.HomeTeam] = pts.get(r.HomeTeam, 0) + (3 if r.y == 0 else 1 if r.y == 1 else 0)
            pts[r.AwayTeam] = pts.get(r.AwayTeam, 0) + (3 if r.y == 2 else 1 if r.y == 1 else 0)
        out[(lg, season)] = set(sorted(pts, key=pts.get, reverse=True)[:3])
    return out


# ---------------------------------------------------------------- hypotheses
def run(lab: Path) -> dict:
    df = load(lab)
    L = long_format(df)
    R: dict = {"n_matches": int(len(df)), "n_by_league": df.groupby("league").size().to_dict(),
               "date_range": [str(df.date.min().date()), str(df.date.max().date())]}
    pvals: dict[str, float] = {}

    # H1 / H5: returns and hit rates by probability bin
    rows = []
    for period in ["discovery", "holdout", "all"]:
        S = L if period == "all" else L[L.period == period]
        for lab_ in P_LABELS:
            g = S[S.pbin == lab_]
            pt, lo, hi, _ = boot_ci(g.ret.to_numpy(), g.date.to_numpy())
            gb = g.dropna(subset=["ret_b365"])
            rows.append({"period": period, "bin": lab_, "n": len(g), "hit_rate": g.win.mean(),
                         "mean_fair_p": g.p.mean(), "roi_pinnacle_close": pt, "ci_lo": lo, "ci_hi": hi,
                         "roi_b365": gb.ret_b365.mean()})
    R["H1_H5_bins"] = rows
    H = L[L.period == "holdout"]
    dog, fav = H[H.p < 0.33], H[H.p >= 0.50]
    d = boot_ci_pair(dog.ret.to_numpy(), fav.ret.to_numpy(), dog.date.to_numpy(), fav.date.to_numpy())
    R["H1_test"] = {"roi_underdogs_minus_favourites": d, "roi_underdogs": float(dog.ret.mean()),
                    "roi_favourites": float(fav.ret.mean())}
    pvals["H1"] = d[3]

    # H2: margins
    R["H2_overround"] = (df.groupby("league")[["or_pin", "or_b365"]].mean() * 100).round(2).to_dict()
    load_rows = []
    for lab_ in P_LABELS:
        g = L[(L.pbin == lab_)]
        load_rows.append({"bin": lab_, "implied_minus_fair_pin": float((1 / g.odds - g.p).mean()),
                          "implied_minus_fair_b365": float((1 / g.odds_b365 - g.p).dropna().mean())})
    R["H2_margin_loading"] = load_rows

    # H3: smaller-league efficiency (holdout)
    cal = {}
    for name, mask in [("G1", H.league == "G1"), ("TOP5", H.league.isin(TOP5))]:
        g = H[mask]
        X = np.column_stack([np.ones(len(g)), logit(g.p.to_numpy())])
        beta, se = logistic_fit(X, g.win.to_numpy())
        # cluster bootstrap for the slope
        mids = g.mid.to_numpy()
        rng = np.random.default_rng(SEED)
        uniq = np.unique(mids)
        pos = {m: np.flatnonzero(mids == m) for m in uniq}
        slopes = []
        for _ in range(500):
            pick = np.concatenate([pos[m] for m in rng.choice(uniq, len(uniq))])
            slopes.append(logistic_fit(X[pick], g.win.to_numpy()[pick])[0][1])
        lo, hi = np.percentile(slopes, [2.5, 97.5])
        p_slope = 2 * min(np.mean(np.array(slopes) <= 1), np.mean(np.array(slopes) >= 1))
        ll_mkt = log_loss_rows(df.loc[(df.period == "holdout") & (df.league.isin(["G1"]) if name == "G1" else df.league.isin(TOP5)), ["pH", "pD", "pA"]].to_numpy(),
                               df.loc[(df.period == "holdout") & (df.league.isin(["G1"]) if name == "G1" else df.league.isin(TOP5)), "y"].to_numpy()).mean()
        cal[name] = {"n_selections": int(len(g)), "intercept": float(beta[0]), "slope": float(beta[1]),
                     "slope_ci": [float(lo), float(hi)], "p_slope_ne_1": float(max(p_slope, 1 / 500)),
                     "market_log_loss": float(ll_mkt), "roi_all_underdogs_p_lt_033": float(g[g.p < 0.33].ret.mean()),
                     "roi_all_favourites_p_ge_050": float(g[g.p >= 0.5].ret.mean())}
    R["H3_calibration"] = cal
    pvals["H3b"] = cal["G1"]["p_slope_ne_1"]

    # H4: head-to-head
    df2 = add_h2h(df)
    rows4 = []
    for side, pcol, sgn, k in [("H", "pH", 1, 0), ("A", "pA", -1, 2)]:
        t = df2[["mid", "date", "period", "y", "h2h_n"]].copy()
        t["p"], t["h2h"] = df2[pcol], sgn * df2["h2h_home"]
        t["win"] = (df2.y == k).astype(int)
        t["odds"] = df2["PSCH" if side == "H" else "PSCA"]
        rows4.append(t)
    T = pd.concat(rows4, ignore_index=True)
    T["ret"] = np.where(T.win == 1, T.odds - 1, -1.0)
    tr, te = T[T.period == "discovery"], T[T.period == "holdout"]
    Xtr0 = np.column_stack([np.ones(len(tr)), logit(tr.p)])
    Xtr1 = np.column_stack([Xtr0, tr.h2h])
    b0, _ = logistic_fit(Xtr0, tr.win.to_numpy())
    b1, se1 = logistic_fit(Xtr1, tr.win.to_numpy())
    Xte0 = np.column_stack([np.ones(len(te)), logit(te.p)])
    Xte1 = np.column_stack([Xte0, te.h2h])
    def bll(X, b, y):
        p = 1 / (1 + np.exp(-X @ b))
        return -(y * np.log(p) + (1 - y) * np.log(1 - p))
    ll0, ll1 = bll(Xte0, b0, te.win.to_numpy()), bll(Xte1, b1, te.win.to_numpy())
    d4 = boot_ci(ll0 - ll1, te.date.to_numpy())
    R["H4a"] = {"h2h_coef_discovery": float(b1[2]), "h2h_coef_se": float(se1[2]),
                "holdout_logloss_market_only": float(ll0.mean()), "holdout_logloss_with_h2h": float(ll1.mean()),
                "improvement": d4[:3], "p": d4[3]}
    pvals["H4a"] = d4[3]
    rule = T[(T.p < 0.40) & (T.h2h_n >= 2) & (T.h2h >= 1)]
    R["H4b"] = {}
    for period in ["discovery", "holdout"]:
        g = rule[rule.period == period]
        base = T[(T.period == period) & (T.p < 0.40)]
        R["H4b"][period] = {"n_bets": int(len(g)), "hit_rate": float(g.win.mean()), "mean_fair_p": float(g.p.mean()),
                            "roi": boot_ci(g.ret.to_numpy(), g.date.to_numpy())[:3],
                            "roi_all_underdogs_p_lt_040_same_period": float(base.ret.mean())}
    pvals["H4b"] = boot_ci(rule[rule.period == "holdout"].ret.to_numpy(), rule[rule.period == "holdout"].date.to_numpy())[3]

    # H6: betting against reputation clubs (previous-season top 3)
    top3 = prev_season_top3(df)
    seasons = sorted(df.season.unique())
    prev = {s: seasons[i - 1] for i, s in enumerate(seasons) if i > 0}
    bets = []
    for r in df.itertuples():
        if r.season not in prev:
            continue
        rep = top3.get((r.league, prev[r.season]), set())
        h_rep, a_rep = r.HomeTeam in rep, r.AwayTeam in rep
        if h_rep == a_rep:
            continue
        # back the non-reputation side
        if h_rep:
            bets.append((r.mid, r.date, r.period, r.pA, r.PSCA, int(r.y == 2)))
        else:
            bets.append((r.mid, r.date, r.period, r.pH, r.PSCH, int(r.y == 0)))
    B = pd.DataFrame(bets, columns=["mid", "date", "period", "p", "odds", "win"])
    B["ret"] = np.where(B.win == 1, B.odds - 1, -1.0)
    fine = np.arange(0, 1.05, 0.05)
    L["fbin"] = pd.cut(L.p, fine)
    B["fbin"] = pd.cut(B.p, fine)
    R["H6"] = {}
    for period in ["discovery", "holdout"]:
        binmean = L[L.period == period].groupby("fbin", observed=True).ret.mean()
        g = B[B.period == period].copy()
        g["excess"] = g.ret - g.fbin.map(binmean).astype(float)
        e = boot_ci(g.excess.to_numpy(), g.date.to_numpy())
        R["H6"][period] = {"n_bets": int(len(g)), "roi": float(g.ret.mean()), "excess_vs_same_price_bets": e[:3], "p": e[3]}
    pvals["H6"] = R["H6"]["holdout"]["p"]

    # H7: price drift (Pinnacle open -> close), holdout
    M = L[(L.period == "holdout") & (L.odds_open > 1)].copy()
    M["drift"] = np.log(M.odds / M.odds_open)
    X = np.column_stack([np.ones(len(M)), logit(M.p), M.drift])
    b7, se7 = logistic_fit(X, M.win.to_numpy())
    z = b7[2] / se7[2]
    drifters, steamers = M[M.drift >= np.log(1.05)], M[M.drift <= -np.log(1.05)]
    R["H7"] = {"n": int(len(M)), "drift_coef": float(b7[2]), "se": float(se7[2]),
               "p_two_sided_naive_se": float(2 * stats.norm.sf(abs(z))),
               "note": "standard errors ignore within-match correlation of the 3 selections",
               "drifters": {"n": int(len(drifters)), "roi_close": float(drifters.ret.mean()), "hit": float(drifters.win.mean()), "mean_p": float(drifters.p.mean())},
               "steamers": {"n": int(len(steamers)), "roi_close": float(steamers.ret.mean()), "hit": float(steamers.win.mean()), "mean_p": float(steamers.p.mean())}}
    pvals["H7"] = R["H7"]["p_two_sided_naive_se"]

    # H8: first-half share of goals for opponents of strong home favourites
    G = df.dropna(subset=["HTHG", "HTAG"])
    G = G[G.period == "holdout"]
    sf = G[G.pH >= 0.60]
    share_sf = sf.HTAG.sum() / sf.FTAG.sum()
    share_all = G.HTAG.sum() / G.FTAG.sum()
    def share(idx):
        return G.HTAG.to_numpy()[idx].sum() / max(G.FTAG.to_numpy()[idx].sum(), 1)
    rng = np.random.default_rng(SEED)
    is_sf = (G.pH >= 0.60).to_numpy()
    dates = G.date.to_numpy()
    ud = np.unique(dates)
    pos = {d_: np.flatnonzero(dates == d_) for d_ in ud}
    diffs = []
    for _ in range(N_BOOT):
        pick = np.concatenate([pos[d_] for d_ in rng.choice(ud, len(ud))])
        a = pick[is_sf[pick]]
        diffs.append(share(a) - share(pick))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    p8 = 2 * min(np.mean(np.array(diffs) <= 0), np.mean(np.array(diffs) >= 0))
    trail = (sf.HTHG < sf.HTAG).mean()
    R["H8"] = {"n_strong_home_fav_matches": int(len(sf)), "opp_1H_goal_share_vs_strong_fav": float(share_sf),
               "away_1H_goal_share_all_matches": float(share_all), "difference_ci": [float(share_sf - share_all), float(lo), float(hi)],
               "p": float(max(p8, 1 / N_BOOT)), "strong_fav_trailing_at_HT_rate": float(trail),
               "strong_fav_fulltime_win_rate": float((sf.y == 0).mean()), "mean_fair_pH": float(sf.pH.mean())}
    pvals["H8"] = R["H8"]["p"]

    # H9: form windows + H11 benchmarks
    F = add_elo(add_form(df))
    F = F.dropna(subset=["ppg_h20", "ppg_a20"])
    tr, te = F[F.period == "discovery"], F[F.period == "holdout"]
    yte = te.y.to_numpy()
    lls = {}
    for w in (5, 10, 20):
        P = multinomial_fit_predict(tr[[f"ppg_h{w}", f"ppg_a{w}"]].to_numpy(), tr.y, te[[f"ppg_h{w}", f"ppg_a{w}"]].to_numpy())
        lls[f"form{w}"] = log_loss_rows(P, yte)
    mk = lambda D: np.column_stack([logit(D.pH), logit(D.pA)])
    lls["market_recal"] = log_loss_rows(multinomial_fit_predict(mk(tr), tr.y, mk(te)), yte)
    lls["market_plus_form20"] = log_loss_rows(multinomial_fit_predict(np.column_stack([mk(tr), tr.ppg_h20, tr.ppg_a20]), tr.y,
                                                                    np.column_stack([mk(te), te.ppg_h20, te.ppg_a20])), yte)
    lls["market_raw"] = log_loss_rows(te[["pH", "pD", "pA"]].to_numpy(), yte)
    lls["elo"] = log_loss_rows(multinomial_fit_predict(tr[["elo_diff"]].to_numpy(), tr.y, te[["elo_diff"]].to_numpy()), yte)
    base = np.bincount(tr.y, minlength=3) / len(tr)
    lls["base_rates"] = log_loss_rows(np.tile(base, (len(te), 1)), yte)
    dd = te.date.to_numpy()
    R["H9_H11_logloss_holdout"] = {k: float(v.mean()) for k, v in lls.items()}
    R["H9_H11_n_holdout"] = int(len(te))
    c20_5 = boot_ci(lls["form5"] - lls["form20"], dd)
    c20_10 = boot_ci(lls["form10"] - lls["form20"], dd)
    cmf = boot_ci(lls["market_recal"] - lls["market_plus_form20"], dd)
    cme = boot_ci(lls["elo"] - lls["market_raw"], dd)
    R["H9"] = {"form20_better_than_form5": c20_5[:3], "p_20v5": c20_5[3],
               "form20_better_than_form10": c20_10[:3], "p_20v10": c20_10[3],
               "form20_adds_to_market": cmf[:3], "p_form_adds": cmf[3]}
    pvals["H9"] = cmf[3]
    R["H11"] = {"market_better_than_elo_logloss": cme[:3]}
    # reliability of market (holdout, all selections)
    Hs = L[L.period == "holdout"].copy()
    Hs["dec"] = pd.qcut(Hs.p, 10, labels=False, duplicates="drop")
    rel = Hs.groupby("dec").agg(mean_p=("p", "mean"), freq=("win", "mean"), n=("win", "size"))
    R["H11"]["reliability"] = rel.round(4).reset_index().to_dict(orient="records")
    R["H11"]["ece"] = float((rel.n * (rel.mean_p - rel.freq).abs()).sum() / rel.n.sum())

    # H10: track-record arithmetic for 48-25 at 14.9% ROI (flat stakes, single average price implied)
    n, w, roi = 73, 48, 0.149
    o = (roi * n + (n - w)) / w + 1
    p_hat = w / n
    sd = np.sqrt(p_hat * (1 - p_hat)) * o
    se = sd / np.sqrt(n)
    R["H10"] = {"implied_avg_decimal_odds": round(o, 3), "break_even_hit_rate": round(1 / o, 3),
                "observed_hit_rate": round(p_hat, 3), "roi_95ci": [round(roi - 1.96 * se, 3), round(roi + 1.96 * se, 3)],
                "p_value_hit_rate_vs_break_even": float(stats.binomtest(w, n, 1 / o, alternative="greater").pvalue),
                "assumption": "flat stakes at one average price; real prices vary, which widens the interval"}

    R["multiple_testing_BH"] = bh(pvals)
    return R


if __name__ == "__main__":
    lab = Path(sys.argv[1])
    res = run(lab)
    out = lab / "results" / "results.json"
    out.write_text(json.dumps(res, indent=2, default=lambda x: x if not hasattr(x, "item") else x.item()))
    print(json.dumps(res, indent=1, default=str)[:20000])
