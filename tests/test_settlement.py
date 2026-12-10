import pytest

from quant90.core.settlement import (MarketKey, Result as R, profit, settle_1x2, settle_asian_handicap, settle_btts,
                                     settle_dnb, settle_double_chance, settle_total)


@pytest.mark.parametrize("hg,ag,line,expected", [
    (1, 0, -0.5, R.WIN), (0, 0, -0.5, R.LOSS),
    (1, 0, -1.0, R.PUSH), (2, 0, -1.0, R.WIN),
    (1, 0, -0.75, R.HALF_WIN), (2, 0, -0.75, R.WIN), (0, 0, -0.75, R.LOSS),
    (0, 0, -0.25, R.HALF_LOSS), (0, 0, 0.25, R.HALF_WIN), (0, 1, 0.25, R.LOSS),
    (0, 1, 1.25, R.HALF_WIN), (0, 0, 0.0, R.PUSH),
])
def test_asian_handicap_home(hg, ag, line, expected):
    assert settle_asian_handicap(hg, ag, "home", line) == expected


def test_asian_handicap_away_mirror():
    assert settle_asian_handicap(0, 1, "away", -0.75) == R.HALF_WIN
    with pytest.raises(ValueError):
        settle_asian_handicap(1, 0, "home", -0.3)


@pytest.mark.parametrize("goals,sel,line,expected", [
    (3, "over", 2.5, R.WIN), (2, "over", 2.5, R.LOSS), (2, "over", 2.0, R.PUSH),
    (3, "over", 2.75, R.HALF_WIN), (2, "under", 2.25, R.HALF_WIN), (3, "under", 2.75, R.HALF_LOSS),
])
def test_totals(goals, sel, line, expected):
    assert settle_total(goals, sel, line) == expected


def test_simple_markets():
    assert settle_1x2(2, 1, "H") == R.WIN and settle_1x2(1, 1, "D") == R.WIN and settle_1x2(1, 1, "H") == R.LOSS
    assert settle_dnb(1, 1, "H") == R.PUSH and settle_dnb(0, 1, "A") == R.WIN
    assert settle_btts(1, 1, "yes") == R.WIN and settle_btts(1, 0, "yes") == R.LOSS
    assert settle_double_chance(0, 0, "1X") == R.WIN and settle_double_chance(0, 1, "1X") == R.LOSS


def test_profit():
    assert profit(R.WIN, 2.5) == pytest.approx(1.5)
    assert profit(R.HALF_WIN, 2.0) == pytest.approx(0.5)
    assert profit(R.HALF_LOSS, 2.0) == -0.5
    assert profit(R.PUSH, 9.0) == 0 and profit(R.VOID, 9.0) == 0


def test_market_key_roundtrip():
    k = MarketKey.parse("FT:AH:-0.75")
    assert (k.period, k.market, k.line) == ("FT", "AH", -0.75)
    assert str(k) == "FT:AH:-0.75" and str(MarketKey.parse("1H:1X2")) == "1H:1X2"
    with pytest.raises(ValueError):
        MarketKey.parse("XX:1X2")
