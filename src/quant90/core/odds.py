"""Odds formats, implied probabilities, overround and margin removal.

All functions are pure and deterministic. Fractions are handled with exact rationals.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Iterable, Sequence

import numpy as np
from scipy.optimize import brentq


class OddsError(ValueError):
    pass


def fractional_to_decimal(frac: str) -> float:
    """'5/2' -> 3.5, 'evs' -> 2.0."""
    s = frac.strip().lower()
    if s in {"evs", "evens", "even"}:
        return 2.0
    try:
        num, den = s.split("/")
        value = Fraction(int(num), int(den)) + 1
    except (ValueError, ZeroDivisionError) as exc:
        raise OddsError(f"invalid fractional odds: {frac!r}") from exc
    if value <= 1:
        raise OddsError(f"fractional odds must be positive: {frac!r}")
    return float(value)


def american_to_decimal(american: int | float | str) -> float:
    """+150 -> 2.5, -200 -> 1.5."""
    a = float(american)
    if -100 < a < 100:
        raise OddsError(f"invalid American odds: {american!r}")
    if a > 0:
        return float(Fraction(int(round(a)), 100) + 1)
    return float(Fraction(100, int(round(-a))) + 1)


def to_decimal(value: str | float, fmt: str) -> float:
    fmt = fmt.lower()
    if fmt == "decimal":
        d = float(value)
        if d <= 1.0:
            raise OddsError(f"decimal odds must exceed 1.0: {value!r}")
        return d
    if fmt == "fractional":
        return fractional_to_decimal(str(value))
    if fmt == "american":
        return american_to_decimal(value)
    raise OddsError(f"unknown odds format {fmt!r}")


def implied(odds: Sequence[float]) -> np.ndarray:
    o = np.asarray(odds, dtype=float)
    if (o <= 1.0).any():
        raise OddsError("all decimal odds must exceed 1.0")
    return 1.0 / o


def overround(odds: Sequence[float]) -> float:
    """Bookmaker margin: sum of implied probabilities minus one."""
    return float(implied(odds).sum() - 1.0)


def devig_proportional(odds: Sequence[float]) -> np.ndarray:
    p = implied(odds)
    return p / p.sum()


def devig_power(odds: Sequence[float]) -> np.ndarray:
    """p_i = (1/o_i)^k with k solving sum p_i = 1. Removes more margin from longshots."""
    p = implied(odds)
    if p.sum() <= 1.0:
        return p / p.sum()
    k = brentq(lambda k: (p ** k).sum() - 1.0, 1.0, 50.0)
    return p ** k


def devig_shin(odds: Sequence[float]) -> np.ndarray:
    """Shin (1993) method, solving for the insider-trading proportion z."""
    p = implied(odds)
    s = p.sum()
    if s <= 1.0:
        return p / s
    n = len(p)

    def probs(z: float) -> np.ndarray:
        return (np.sqrt(z ** 2 + 4 * (1 - z) * p ** 2 / s) - z) / (2 * (1 - z))

    z = brentq(lambda z: probs(z).sum() - 1.0, 0.0, 0.999)
    return probs(z)


DEVIG_METHODS = {"proportional": devig_proportional, "power": devig_power, "shin": devig_shin}


def devig(odds: Sequence[float], method: str = "power") -> np.ndarray:
    try:
        return DEVIG_METHODS[method](odds)
    except KeyError as exc:
        raise OddsError(f"unknown de-vig method {method!r}") from exc


def fair_odds(prob: float) -> float:
    if not 0 < prob <= 1:
        raise OddsError("probability must be in (0, 1]")
    return 1.0 / prob


def expected_return(prob: float, decimal_odds: float) -> float:
    """Hypothetical expected profit per unit staked. Not a recommendation."""
    return prob * decimal_odds - 1.0


def devig_rows(rows: Iterable[Sequence[float]], method: str = "power") -> np.ndarray:
    return np.vstack([devig(r, method) for r in rows])
