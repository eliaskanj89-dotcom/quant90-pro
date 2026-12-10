"""Adapter tests on small synthetic inputs (test fixtures only; never written to the database)."""
from datetime import date

import pandas as pd
import pytest

from quant90.adapters.base import ProviderNotConfigured
from quant90.adapters.football_data_uk import FootballDataUK, season_code, season_label
from quant90.adapters.future_providers import Sportmonks, SportradarSplits, TheOddsAPI
from quant90.adapters.openfootball_ucl import OpenFootballUCL

UCL_SAMPLE = """
▪ Group A
  Tue Sep 17
    21:00  Club Brugge KV (BEL)   v Paris Saint-Germain (FRA)   0-3 (0-1)
  Tue Feb 18
    21:00  Real Madrid CF (ESP)  v Manchester City (ENG)   1-2 (1-0)
▪ Final
  Sun Aug 23 2020
    21:00  Paris Saint-Germain (FRA)  v FC Bayern München (GER)   0-1 (0-0)
  Wed Mar 11
    21:00  Liverpool FC (ENG)  v Club Atlético de Madrid (ESP)   2-3 a.e.t. (1-0, 1-0)
    21:00  RB Leipzig (GER)  v Tottenham Hotspur (ENG)   4-2 pen. 1-1 a.e.t. (1-1)
"""


def test_openfootball_parse_years_scores_and_extra_time():
    rows = OpenFootballUCL.parse(UCL_SAMPLE, "2019-20")
    assert [r["match_date"] for r in rows] == [date(2019, 9, 17), date(2020, 2, 18), date(2020, 8, 23),
                                                date(2020, 3, 11), date(2020, 3, 11)]
    assert rows[0]["fthg"] == 0 and rows[0]["ftag"] == 3 and rows[0]["htag"] == 1 and rows[0]["stage"] == "Group A"
    aet = rows[3]
    assert (aet["fthg"], aet["ftag"]) == (1, 0) and aet["result_note"] == "a.e.t. 2-3"
    pens = rows[4]
    assert (pens["fthg"], pens["ftag"]) == (1, 1) and pens["result_note"] == "a.e.t. 1-1; pens 4-2"


def test_season_codes():
    assert season_code(2019) == "1920" and season_label("1920") == "2019/20" and season_label("9394") == "1993/94"


def test_football_data_price_rows_skip_incomplete_and_parse_ah():
    row = pd.Series({"PSH": 2.0, "PSD": 3.5, "PSA": 4.0, "PSCH": 1.9, "PSCD": 3.6, "PSCA": "",
                     "AHh": -0.5, "B365AHH": 1.95, "B365AHA": 1.95, "P>2.5": 1.8, "P<2.5": 2.1})
    rows = FootballDataUK.price_rows(row)
    keys = {(r["bookmaker_id"], r["market_key"], r["phase"]) for r in rows}
    assert ("pinnacle", "FT:1X2", "pre_match_snapshot") in keys
    assert ("pinnacle", "FT:1X2", "closing") not in keys  # PSCA missing -> whole market skipped, never filled
    assert ("bet365", "FT:AH:-0.5", "pre_match_snapshot") in keys
    assert ("pinnacle", "FT:TOTAL:2.5", "pre_match_snapshot") in keys
    assert all(r["capture_note"] for r in rows)


def test_football_data_checksum_mismatch(tmp_path):
    p = tmp_path / "E0_2021.csv"
    p.write_text("Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\nE0,14/08/2020,A,B,1,0\n")
    with pytest.raises(ValueError):
        FootballDataUK.read(p, "0" * 64)
    assert FootballDataUK.read(p).match_date.iloc[0] == date(2020, 8, 14)


@pytest.mark.parametrize("cls", [Sportmonks, TheOddsAPI, SportradarSplits])
def test_paid_providers_need_key_and_owner_approval(cls, monkeypatch):
    a = cls()
    monkeypatch.delenv(a.env_key, raising=False)
    monkeypatch.delenv("QUANT90_ALLOW_PAID_PROVIDERS", raising=False)
    assert a.health().status == "not_configured"
    with pytest.raises(ProviderNotConfigured):
        a._require()
    monkeypatch.setenv(a.env_key, "dummy")
    with pytest.raises(ProviderNotConfigured):
        a._require()  # key alone is not enough
    monkeypatch.setenv("QUANT90_ALLOW_PAID_PROVIDERS", "1")
    assert a.health().status == "untested"


def test_statsbomb_shot_summary_excludes_shootout():
    from quant90.adapters.statsbomb import shot_summary

    def shot(team, pid, outcome, xg, period=1):
        return {"type": {"name": "Shot"}, "period": period, "team": {"name": team},
                "player": {"id": pid, "name": f"p{pid}"}, "shot": {"outcome": {"name": outcome}, "statsbomb_xg": xg}}
    ev = [shot("A", 1, "Goal", 0.3), shot("A", 1, "Saved", 0.1), shot("B", 2, "Off T", 0.05),
          shot("B", 2, "Goal", 0.76, period=5), {"type": {"name": "Pass"}}]
    teams, players = shot_summary(ev)
    assert teams["A"] == {"shots": 2, "shots_on_target": 2, "goals": 1, "xg": pytest.approx(0.4)}
    assert teams["B"]["shots"] == 1 and teams["B"]["goals"] == 0
    assert players[1]["goals"] == 1 and players[2]["team"] == "B"
