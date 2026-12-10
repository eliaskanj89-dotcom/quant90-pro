"""Multi-sport parsing, idempotent ingest and reconciliation, on small synthetic files (test fixtures only)."""
import csv
import hashlib
import io
import zipfile

import pytest

from quant90.adapters.multisport import F1DB, FiveThirtyEightNBA, InternationalResults, NFLverseSchedules, RetrosheetGameLogs
from quant90.ingest.multisport import ensure_source, ingest_events
from quant90.reporting.monitor import issue_counts, provider_status
from quant90.storage.db import ReconciliationLog, SportEvent, SportEventLine

NFL = ("game_id,season,game_type,week,gameday,gametime,away_team,away_score,home_team,home_score,location,"
       "away_moneyline,home_moneyline,spread_line,away_spread_odds,home_spread_odds,total_line,under_odds,over_odds,overtime,roof,stadium,referee\n"
       "2026_01_A_B,2026,REG,1,2026-09-10,20:20,A,20,B,24,Home,150,-170,3.5,-110,-110,44.5,-110,-110,0,dome,X,Ref\n"
       "2026_15_C_D,2026,REG,15,2026-12-14,13:00,C,,D,,Neutral,,,,,,,,,,,,\n"
       "2026_15_E_F,2026,REG,15,2026-12-14,16:25,E,,F,,Home,120,-140,2.5,-110,-110,41,-110,-110,,,,\n")


def put(adapter, files: dict[str, bytes]):
    adapter.dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, body in files.items():
        (adapter.dir / name).write_bytes(body)
        rows.append({"file": name, "url": "test", "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
                     "retrieved_at": "2026-12-10T00:00:00+00:00"})
    with adapter.manifest_path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def test_nfl_parse_lines_and_status(tmp_path):
    a = NFLverseSchedules(tmp_path)
    put(a, {"games.csv": NFL.encode()})
    ev = a.events()
    done, sched, upcoming = ev
    assert {l["phase"] for l in upcoming["lines"]} == {"snapshot_2026-12-10"}  # pre-game line, dated by retrieval
    assert done["status"] == "completed" and sched["status"] == "scheduled" and sched["neutral"]
    lines = {(l["market"], l["selection"]): l for l in done["lines"]}
    assert lines[("spread", "home")]["line"] == -3.5  # home favoured by 3.5
    assert lines[("moneyline", "home")]["odds_decimal"] == pytest.approx(1 + 100 / 170)
    assert sched["lines"] == []  # nothing published -> nothing stored
    assert {l["phase"] for l in done["lines"]} == {"closing"}


def test_other_parsers(tmp_path):
    r = RetrosheetGameLogs(tmp_path)
    put(r, {"GL2025.TXT": b'"20250318","0","Tue","LAN","NL",1,"CHN","NL",1,4,1,54,"N","","","","TOK01",42365\n'})
    g = r.events()[0]
    assert (g["home"], g["away"], g["home_score"], g["away_score"]) == ("CHN", "LAN", 1.0, 4.0)
    n = FiveThirtyEightNBA(tmp_path)
    hdr = ("gameorder,game_id,lg_id,_iscopy,year_id,date_game,seasongame,is_playoffs,team_id,fran_id,pts,elo_i,elo_n,win_equiv,"
           "opp_id,opp_fran,opp_pts,opp_elo_i,opp_elo_n,game_location,game_result,forecast,notes\n")
    put(n, {"nbaallelo.csv": (hdr + "1,G1,NBA,0,1990,11/3/1989,1,0,AAA,A,100,1500,1510,41,BBB,B,90,1550,1540,A,W,0.3,\n"
                                    "1,G1,NBA,1,1990,11/3/1989,1,0,BBB,B,90,1550,1540,41,AAA,A,100,1500,1510,H,L,0.7,\n").encode()})
    e = n.events()
    assert len(e) == 1 and e[0]["home"] == "BBB" and e[0]["forecast"]["prob_home"] == pytest.approx(0.7)
    i = InternationalResults(tmp_path)
    put(i, {"results.csv": b"date,home_team,away_team,home_score,away_score,tournament,city,country,neutral\n"
                           b"2026-11-17,Iraq,Iran,1,1,Friendly,Basra,Iraq,FALSE\n2027-03-20,X,Y,NA,NA,Friendly,Z,Z,TRUE\n"})
    assert [x["status"] for x in i.events()] == ["completed", "scheduled"]
    f = F1DB(tmp_path)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("f1db-grands-prix.csv", '"id","fullName"\n"monaco","Monaco Grand Prix"\n')
        z.writestr("f1db-drivers.csv", '"id","name"\n"d1","Driver One"\n')
        z.writestr("f1db-constructors.csv", '"id","name"\n"c1","Team One"\n')
        z.writestr("f1db-races.csv", '"id","year","round","date","time","grandPrixId","officialName","circuitId","laps"\n'
                                     '"1","2026","8","2026-06-07","13:00:00","monaco","x","monaco","78"\n')
        z.writestr("f1db-races-race-results.csv", '"raceId","positionNumber","positionText","driverId","constructorId",'
                                                  '"gridPositionNumber","points","reasonRetired"\n"1","1","1","d1","c1","2","25",""\n')
    put(f, {"f1db-csv.zip": buf.getvalue()})
    race = f.events()[0]
    assert race["name"] == "Monaco Grand Prix" and race["results"][0]["competitor"] == "Driver One"


def test_checksum_enforced(tmp_path):
    a = NFLverseSchedules(tmp_path)
    put(a, {"games.csv": NFL.encode()})
    (a.dir / "games.csv").write_text(NFL + "tampered\n")
    with pytest.raises(ValueError):
        a.events()


def test_ingest_idempotent_and_reconciles(session, tmp_path):
    a = NFLverseSchedules(tmp_path)
    put(a, {"games.csv": NFL.encode()})
    ensure_source(session, a)
    r1 = ingest_events(session, a, a.events())
    assert r1["new_events"] == 3 and r1["lines_added"] == 12
    r2 = ingest_events(session, a, a.events())
    assert r2["new_events"] == 0 and r2["lines_added"] == 0 and r2["changed_events"] == 0
    # the scheduled game gets a result (normal, not logged) and the finished game is corrected (logged)
    corrected = NFL.replace("A,20,B,24", "A,20,B,27").replace("C,,D,,Neutral", "C,10,D,13,Neutral")
    corrected = corrected.replace("44.5,-110,-110", "45.5,-110,-110")
    put(a, {"games.csv": corrected.encode()})
    r3 = ingest_events(session, a, a.events())
    assert r3["changed_events"] == 2
    logs = session.query(ReconciliationLog).all()
    kinds = sorted(l.kind for l in logs)
    assert kinds == ["line_changed_not_applied", "line_changed_not_applied", "result_changed"]
    assert session.query(SportEvent).filter_by(source_key="2026_01_A_B").one().home_score == 27
    assert session.query(SportEventLine).filter_by(market="total", selection="over", phase="closing").one().line == 44.5  # first value kept
    assert issue_counts(session)["result_changed"] == 1
    assert {p["source"]: p["state"] for p in provider_status(session)}["nflverse"] == "never_synced"


def test_generic_elo_is_pre_game():
    import pandas as pd

    from quant90.backtest.multisport_eval import elo_pre
    df = pd.DataFrame({"season": ["2020"] * 3, "home": ["A", "B", "A"], "away": ["B", "A", "B"],
                       "hs": [30, 10, 20], "as_": [10, 20, 21], "neutral": [False] * 3})
    a = elo_pre(df, k=20, home=50, regress=0.3)
    df2 = df.copy()
    df2.loc[2, ["hs", "as_"]] = [50, 0]
    assert (elo_pre(df2, k=20, home=50, regress=0.3) == a).all()  # last result cannot affect any pre-game value
    assert a[0] == 50  # equal ratings, home advantage only
