import numpy as np
import pytest

from quant90.core import odds


def test_format_conversion():
    assert odds.fractional_to_decimal("5/2") == pytest.approx(3.5)
    assert odds.fractional_to_decimal("evs") == 2.0
    assert odds.american_to_decimal(150) == pytest.approx(2.5)
    assert odds.american_to_decimal(-200) == pytest.approx(1.5)
    assert odds.to_decimal("2.10", "decimal") == pytest.approx(2.1)
    with pytest.raises(odds.OddsError):
        odds.to_decimal("1.0", "decimal")
    with pytest.raises(odds.OddsError):
        odds.fractional_to_decimal("abc")


def test_overround_and_devig_sum_to_one():
    o = [2.0, 3.4, 4.2]
    assert odds.overround(o) == pytest.approx(1 / 2 + 1 / 3.4 + 1 / 4.2 - 1)
    for m in ("proportional", "power", "shin"):
        p = odds.devig(o, m)
        assert p.sum() == pytest.approx(1.0, abs=1e-9)
        assert np.all(p > 0)
        assert p[0] > p[1] > p[2]


def test_devig_fair_book_is_identity():
    o = [2.0, 4.0, 4.0]  # implied sums to exactly 1
    for m in ("proportional", "power", "shin"):
        assert odds.devig(o, m) == pytest.approx([0.5, 0.25, 0.25], abs=1e-6)


def test_power_and_shin_shade_longshots_more_than_proportional():
    o = [1.25, 6.0, 13.0]
    prop, pw, sh = (odds.devig(o, m) for m in ("proportional", "power", "shin"))
    assert pw[2] < prop[2] and sh[2] < prop[2]


def test_expected_return_and_fair_odds():
    assert odds.fair_odds(0.25) == pytest.approx(4.0)
    assert odds.expected_return(0.5, 2.1) == pytest.approx(0.05)
    with pytest.raises(odds.OddsError):
        odds.devig([2.0, 2.0], "nope")
