"""Settlement of canonical markets, including Asian quarter lines, pushes and voids.

Returns a settlement fraction per unit stake:
  win = +1 (paid at odds), half_win, push (stake back), half_loss, loss, void.
`profit(...)` converts a result into profit per unit stake at given decimal odds.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Result(str, Enum):
    WIN = "win"
    HALF_WIN = "half_win"
    PUSH = "push"
    HALF_LOSS = "half_loss"
    LOSS = "loss"
    VOID = "void"


def profit(result: Result, decimal_odds: float) -> float:
    return {
        Result.WIN: decimal_odds - 1.0,
        Result.HALF_WIN: (decimal_odds - 1.0) / 2.0,
        Result.PUSH: 0.0,
        Result.VOID: 0.0,
        Result.HALF_LOSS: -0.5,
        Result.LOSS: -1.0,
    }[result]


def _single_line(margin: float) -> Result:
    if margin > 0:
        return Result.WIN
    if margin < 0:
        return Result.LOSS
    return Result.PUSH


def _combine(a: Result, b: Result) -> Result:
    pair = {a, b}
    if pair == {Result.WIN}:
        return Result.WIN
    if pair == {Result.LOSS}:
        return Result.LOSS
    if pair == {Result.PUSH}:
        return Result.PUSH
    if pair == {Result.WIN, Result.PUSH}:
        return Result.HALF_WIN
    if pair == {Result.LOSS, Result.PUSH}:
        return Result.HALF_LOSS
    raise ValueError(f"impossible split-line combination {a}, {b}")


def _split(line: float) -> tuple[float, float] | None:
    q = round(line * 4)
    if abs(line * 4 - q) > 1e-9:
        raise ValueError(f"line must be a multiple of 0.25: {line}")
    if q % 2 == 0:
        return None
    return (line - 0.25, line + 0.25)


def settle_asian_handicap(home_goals: int, away_goals: int, side: str, line: float) -> Result:
    """`line` is the handicap applied to `side` ('home' or 'away'), e.g. home -0.75."""
    diff = home_goals - away_goals if side == "home" else away_goals - home_goals
    parts = _split(line)
    if parts is None:
        return _single_line(diff + line)
    return _combine(_single_line(diff + parts[0]), _single_line(diff + parts[1]))


def settle_total(total_goals: int, selection: str, line: float) -> Result:
    """Over/under on `line` (quarter lines supported)."""
    sign = 1 if selection == "over" else -1
    parts = _split(line)
    if parts is None:
        return _single_line(sign * (total_goals - line))
    return _combine(_single_line(sign * (total_goals - parts[0])), _single_line(sign * (total_goals - parts[1])))


def settle_1x2(home_goals: int, away_goals: int, selection: str) -> Result:
    outcome = "H" if home_goals > away_goals else ("A" if away_goals > home_goals else "D")
    return Result.WIN if selection == outcome else Result.LOSS


def settle_dnb(home_goals: int, away_goals: int, selection: str) -> Result:
    """Draw no bet: draw refunds the stake (push)."""
    if home_goals == away_goals:
        return Result.PUSH
    return settle_1x2(home_goals, away_goals, selection)


def settle_btts(home_goals: int, away_goals: int, selection: str) -> Result:
    yes = home_goals > 0 and away_goals > 0
    return Result.WIN if (selection == "yes") == yes else Result.LOSS


def settle_double_chance(home_goals: int, away_goals: int, selection: str) -> Result:
    outcome = "H" if home_goals > away_goals else ("A" if away_goals > home_goals else "D")
    allowed = {"1X": {"H", "D"}, "12": {"H", "A"}, "X2": {"D", "A"}}[selection]
    return Result.WIN if outcome in allowed else Result.LOSS


@dataclass(frozen=True)
class MarketKey:
    """Canonical market key: '{period}:{market}[:{line}]', e.g. 'FT:AH:-0.75'."""
    period: str
    market: str
    line: float | None = None

    def __str__(self) -> str:
        return f"{self.period}:{self.market}" + (f":{self.line:g}" if self.line is not None else "")

    @classmethod
    def parse(cls, key: str) -> "MarketKey":
        parts = key.split(":")
        if len(parts) not in (2, 3) or parts[0] not in {"FT", "1H", "2H"}:
            raise ValueError(f"invalid market key {key!r}")
        return cls(parts[0], parts[1], float(parts[2]) if len(parts) == 3 else None)
