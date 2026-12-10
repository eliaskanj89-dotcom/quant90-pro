"""Dixon-Coles (1997) bivariate Poisson with low-score correction and time decay.

Own implementation (no third-party model code). Fitted by weighted maximum likelihood with an
analytic gradient. rho fixed at 0 gives the independent Poisson model. The model abstains for a
fixture when either team has fewer than `min_matches` games in the training window.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import poisson

MAX_GOALS = 10


class DixonColes:
    family = "independent"

    def __init__(self, xi: float = 0.0019, window_days: int = 1095, min_matches: int = 5, fit_rho: bool = True):
        self.xi, self.window, self.min_matches, self.fit_rho = xi, window_days, min_matches, fit_rho
        self.name = "dixon_coles" if fit_rho else "poisson"
        self.version = f"1-xi{xi}"
        self.params: dict[str, dict] = {}
        self._warm: dict[str, np.ndarray] = {}

    # ------------------------------------------------------------------ fitting
    def _fit_comp(self, g: pd.DataFrame, cutoff: pd.Timestamp, comp: str) -> dict | None:
        g = g[g.date >= cutoff - pd.Timedelta(days=self.window)]
        if len(g) < 100:
            return None
        teams = pd.Index(sorted(set(g.home_id) | set(g.away_id)))
        h = teams.get_indexer(g.home_id)
        a = teams.get_indexer(g.away_id)
        x, y = g.fthg.to_numpy(float), g.ftag.to_numpy(float)
        neutral = g.neutral.to_numpy(bool) if "neutral" in g else np.zeros(len(g), bool)
        w = np.exp(-self.xi * (cutoff - g.date).dt.days.to_numpy(float))
        n = len(teams)
        m00, m01, m10, m11 = (x == 0) & (y == 0), (x == 0) & (y == 1), (x == 1) & (y == 0), (x == 1) & (y == 1)

        def nll(theta):
            att, dfn, home, rho = theta[:n], theta[n:2 * n], theta[2 * n], (theta[2 * n + 1] if self.fit_rho else 0.0)
            ll_lam = att[h] + dfn[a] + home * ~neutral
            ll_mu = att[a] + dfn[h]
            lam, mu = np.exp(ll_lam), np.exp(ll_mu)
            tau = np.ones_like(lam)
            tau[m00] = 1 - lam[m00] * mu[m00] * rho
            tau[m01] = 1 + lam[m01] * rho
            tau[m10] = 1 + mu[m10] * rho
            tau[m11] = 1 - rho
            tau = np.maximum(tau, 1e-10)
            ll = w * (np.log(tau) + x * ll_lam - lam + y * ll_mu - mu)
            pen = 100.0 * att.sum() ** 2
            # gradient
            g_lam = x - lam
            g_mu = y - mu
            g_rho = np.zeros_like(lam)
            g_lam[m00] += -lam[m00] * mu[m00] * rho / tau[m00]
            g_mu[m00] += -lam[m00] * mu[m00] * rho / tau[m00]
            g_rho[m00] = -lam[m00] * mu[m00] / tau[m00]
            g_lam[m01] += lam[m01] * rho / tau[m01]
            g_rho[m01] = lam[m01] / tau[m01]
            g_mu[m10] += mu[m10] * rho / tau[m10]
            g_rho[m10] = mu[m10] / tau[m10]
            g_rho[m11] = -1.0 / tau[m11]
            g_lam, g_mu, g_rho = w * g_lam, w * g_mu, w * g_rho
            grad = np.zeros_like(theta)
            grad[:n] = np.bincount(h, g_lam, n) + np.bincount(a, g_mu, n) - 200.0 * att.sum()
            grad[n:2 * n] = np.bincount(a, g_lam, n) + np.bincount(h, g_mu, n)
            grad[2 * n] = (g_lam * ~neutral).sum()
            if self.fit_rho:
                grad[2 * n + 1] = g_rho.sum()
            return -(ll.sum() - pen), -grad

        k = 2 * n + (2 if self.fit_rho else 1)
        theta0 = np.zeros(k)
        theta0[2 * n] = 0.25
        prev = self._warm.get(comp)
        if prev is not None and prev[0] == list(teams):
            theta0 = prev[1]
        bounds = [(-3, 3)] * (2 * n) + [(-1, 1)] + ([(-0.2, 0.2)] if self.fit_rho else [])
        res = minimize(nll, theta0, jac=True, method="L-BFGS-B", bounds=bounds, options={"maxiter": 500})
        self._warm[comp] = (list(teams), res.x)
        counts = pd.concat([g.home_id, g.away_id]).value_counts()
        return {"teams": {t: i for i, t in enumerate(teams)}, "att": res.x[:n], "def": res.x[n:2 * n],
                "home": res.x[2 * n], "rho": res.x[2 * n + 1] if self.fit_rho else 0.0,
                "counts": counts.to_dict(), "converged": bool(res.success), "n_matches": len(g)}

    def fit(self, train: pd.DataFrame):
        cutoff = train.date.max() + pd.Timedelta(days=1)
        self.params = {}
        for comp, g in train.groupby("comp"):
            p = self._fit_comp(g, cutoff, comp)
            if p:
                self.params[comp] = p
        return self

    # ------------------------------------------------------------------ prediction
    def rates(self, comp: str, home_id: str, away_id: str, neutral: bool = False) -> tuple[float, float] | None:
        p = self.params.get(comp)
        if not p:
            return None
        t = p["teams"]
        if home_id not in t or away_id not in t:
            return None
        if p["counts"].get(home_id, 0) < self.min_matches or p["counts"].get(away_id, 0) < self.min_matches:
            return None
        i, j = t[home_id], t[away_id]
        lam = np.exp(p["att"][i] + p["def"][j] + (0 if neutral else p["home"]))
        mu = np.exp(p["att"][j] + p["def"][i])
        return float(lam), float(mu)

    def score_matrix(self, lam: float, mu: float, rho: float) -> np.ndarray:
        g = np.arange(MAX_GOALS + 1)
        M = np.outer(poisson.pmf(g, lam), poisson.pmf(g, mu))
        M[0, 0] *= 1 - lam * mu * rho
        M[0, 1] *= 1 + lam * rho
        M[1, 0] *= 1 + mu * rho
        M[1, 1] *= 1 - rho
        return M / M.sum()

    def predict_matrix(self, comp: str, home_id: str, away_id: str, neutral: bool = False) -> np.ndarray | None:
        r = self.rates(comp, home_id, away_id, neutral)
        if r is None:
            return None
        return self.score_matrix(*r, self.params[comp]["rho"])

    def predict(self, test: pd.DataFrame) -> np.ndarray:
        out = np.full((len(test), 3), np.nan)
        for i, r in enumerate(test.itertuples(index=False)):
            M = self.predict_matrix(r.comp, r.home_id, r.away_id, bool(getattr(r, "neutral", False)))
            if M is not None:
                out[i] = [np.tril(M, -1).sum(), np.trace(M), np.triu(M, 1).sum()]
        return out


def matrix_markets(M: np.ndarray) -> dict[str, float]:
    """Derived market probabilities from a score matrix (for reports and the MCP server)."""
    g = np.arange(M.shape[0])
    tot = g[:, None] + g[None, :]
    return {"home": float(np.tril(M, -1).sum()), "draw": float(np.trace(M)), "away": float(np.triu(M, 1).sum()),
            "over_2_5": float(M[tot > 2.5].sum()), "under_2_5": float(M[tot < 2.5].sum()),
            "btts_yes": float(M[1:, 1:].sum()),
            "exp_home_goals": float((M.sum(1) * g).sum()), "exp_away_goals": float((M.sum(0) * g).sum())}
