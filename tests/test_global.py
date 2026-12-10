"""QUANT90 GLOBAL: parsers, statuses, odds snapshots, collector cadence and new MCP tools (synthetic test fixtures only)."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from quant90.adapters.global_sources import (ClubEloRatings, OpenFootballLeagues, TennisCharting,
                                             TheOddsAPIFree, cricsheet_match, odds_api_events, pgn_headers,
                                             tennis_score_from_points)
from quant90.ingest.global_ingest import collect_one, due, ingest_clubelo_ratings
from quant90.ingest.multisport import ensure_source, ingest_events
from quant90.mcp_server import tools as T
from quant90.storage.db import IngestRun, ReconciliationLog, SportEvent, Team, TeamRating


def put(adapter, files: dict[str, bytes]):
    """Write test files and a matching checksum manifest, as GitHubFileSource.sync would."""
    import csv
    import hashlib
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


def pts(seq):
    """seq of (Set1, Set2, Gm1, Gm2, winner) -> point rows."""
    return [{"Set1": a, "Set2": b, "Gm1": c, "Gm2": d, "PtWinner": w} for a, b, c, d, w in seq]


def test_tennis_score_from_points():
    # 6-4 6-7 6-3 best of 3: last point of each set listed with the state before it
    r = tennis_score_from_points(pts([(0, 0, 5, 4, 1), (1, 0, 6, 6, 2), (1, 1, 5, 3, 1)]), 3)
    assert r["sets"] == [[6, 4], [6, 7], [6, 3]] and r["complete"] and r["winner"] == 1
    # retirement at 3-2 in the second set: no winner recorded
    r = tennis_score_from_points(pts([(0, 0, 5, 4, 1), (1, 0, 3, 1, 2)]), 3)
    assert not r["complete"] and r["winner"] is None


def test_openfootball_parse(tmp_path):
    a = OpenFootballLeagues(tmp_path)
    doc = {"name": "x", "matches": [
        {"round": "Matchday 1", "date": "2025-08-16", "time": "12:30", "team1": "A FC", "team2": "B FC", "score": [1, 0]},
        {"round": "Matchday 1", "date": "2025-08-16", "time": "15:00", "team1": "C FC", "team2": "D FC",
         "score": {"ht": [0, 1], "ft": [2, 1]}},
        {"round": "Matchday 2", "date": "2025-08-23", "team1": "A FC", "team2": "C FC", "status": "canceled"},
        {"round": "Matchday 30", "date": "2099-04-01", "time": "15:00", "team1": "B FC", "team2": "D FC"}]}
    put(a, {"2025-26_en.1.json": json.dumps(doc).encode()})
    ev = a.events()
    assert [e["status"] for e in ev] == ["completed", "completed", "cancelled", "scheduled"]
    assert ev[1]["periods"] == [{"period": "H1", "seq": 1, "home": 0.0, "away": 1.0},
                                {"period": "H2", "seq": 2, "home": 2.0, "away": 0.0}]
    assert ev[0]["competition"] == "Premier League" and ev[0]["start_tz"] == "Europe/London"


def test_tennis_parse(tmp_path):
    a = TennisCharting(tmp_path)
    mid = "20261122-M-Tour_Finals-F-A_B-C_D"
    put(a, {"m-matches.csv": ("match_id,Player 1,Player 2,Pl 1 hand,Pl 2 hand,Date,Tournament,Round,Time,Court,Surface,"
                              "Umpire,Best of,Final TB?,Charted by\n"
                              f"{mid},A B,C D,R,L,20261122,Tour Finals,F,,,Hard,,3,1,x\n").encode(),
            "m-stats-Overview.csv": ("match_id,player,set,serve_pts,aces,dfs,first_in,first_won,second_in,second_won,bk_pts,"
                                     "bp_saved,return_pts,return_pts_won,winners,winners_fh,winners_bh,unforced,unforced_fh,"
                                     "unforced_bh\n" f"{mid},A B,Total,60,5,1,40,30,20,10,2,1,55,20,20,10,10,15,8,7\n").encode(),
            "m-points-2020s.csv": ("match_id,Pt,Set1,Set2,Gm1,Gm2,Pts,Gm#,TbSet,Svr,1st,2nd,Notes,PtWinner\n"
                                   f"{mid},1,0,0,5,3,40-0,9,True,1,,,,1\n{mid},2,1,0,5,2,40-0,8,True,1,,,,1\n").encode()})
    e = a.events()[0]
    assert (e["home_score"], e["away_score"], e["status"]) == (2.0, 0.0, "completed")
    assert e["detail"]["winner"] == "A B" and e["detail"]["surface"] == "Hard"
    assert {s["stat"] for s in e["stats"]} >= {"aces", "return_pts_won"}


def test_cricsheet_and_pgn():
    doc = {"info": {"dates": ["2026-12-01"], "teams": ["X", "Y"], "match_type": "T20", "gender": "male",
                    "event": {"name": "Cup"}, "outcome": {"winner": "Y", "by": {"wickets": 5}}},
           "innings": [{"team": "X", "overs": [{"over": 0, "deliveries": [
               {"batter": "a", "bowler": "b", "runs": {"batter": 4, "extras": 0, "total": 4}},
               {"batter": "a", "bowler": "b", "runs": {"batter": 0, "extras": 1, "total": 1}, "extras": {"wides": 1}},
               {"batter": "a", "bowler": "b", "runs": {"batter": 0, "extras": 0, "total": 0}, "wickets": [{"kind": "bowled"}]}]}]},
               {"team": "Y", "overs": [{"over": 0, "deliveries": [
                   {"batter": "c", "bowler": "d", "runs": {"batter": 6, "extras": 0, "total": 6}}]}]}]}
    m = cricsheet_match(doc, "1")
    assert (m["home_score"], m["away_score"], m["status"]) == (5.0, 6.0, "completed")
    st = {(s["entity"], s["stat"]): s["value"] for s in m["stats"]}
    assert st[("X", "inn1_wickets")] == 1 and st[("X", "inn1_balls")] == 2  # the wide is not a legal ball
    games = pgn_headers('[Event "Open"]\n[White "A"]\n[Black "B"]\n[Result "1-0"]\n\n1. e4 e5 1-0\n\n'
                        '[Event "Open"]\n[White "C"]\n[Black "D"]\n[Result "1/2-1/2"]\n\n1. d4 1/2-1/2\n')
    assert [(g["White"], g["Result"]) for g in games] == [("A", "1-0"), ("C", "1/2-1/2")]


class _Fake:
    meta = TheOddsAPIFree.meta


def test_odds_snapshots_append_only(session):
    t0 = datetime(2026, 12, 10, 8, tzinfo=timezone.utc)
    payload = [{"id": "ev1", "sport_key": "soccer_epl", "sport_title": "EPL", "commence_time": "2026-12-12T15:00:00Z",
                "home_team": "Arsenal", "away_team": "Chelsea",
                "bookmakers": [{"key": "pinnacle", "title": "Pinnacle", "last_update": "2026-12-10T07:59:00Z",
                                "markets": [{"key": "h2h", "outcomes": [{"name": "Arsenal", "price": 1.9},
                                                                         {"name": "Chelsea", "price": 4.2},
                                                                         {"name": "Draw", "price": 3.6}]}]}]}]
    ad = _Fake()
    ensure_source(session, ad)
    r1 = ingest_events(session, ad, odds_api_events(payload, t0))
    r2 = ingest_events(session, ad, odds_api_events(payload, t0))  # same poll replayed: nothing new
    payload[0]["bookmakers"][0]["markets"][0]["outcomes"][0]["price"] = 1.85
    r3 = ingest_events(session, ad, odds_api_events(payload, t0 + timedelta(hours=12)))
    assert (r1["prices_added"], r2["prices_added"], r3["prices_added"]) == (3, 0, 3)
    e = session.query(SportEvent).one()
    d = T.sport_event_detail(session, e.id)["data"]["odds_snapshots"]
    assert d["snapshots"] == 2 and d["best_price"]["home"] == 1.85
    assert sum(v for k, v in d["fair_probs"].items() if k != "method") == pytest.approx(1)


def test_status_changes_and_result_pending(session, tmp_path):
    a = OpenFootballLeagues(tmp_path)
    ensure_source(session, a)
    old = date.today() - timedelta(days=5)
    base = {"sport": "football", "competition": "Premier League", "season": "2026/27", "stage": "MD", "start_local": "15:00",
            "start_tz": "Europe/London", "name": None, "home": "A", "away": "B", "home_score": None, "away_score": None,
            "neutral": False, "detail": None}
    ingest_events(session, a, [dict(base, source_key="k1", event_date=old, status="scheduled"),
                               dict(base, source_key="k2", event_date=date.today() + timedelta(days=3), status="scheduled")])
    assert session.query(SportEvent).filter_by(source_key="k1").one().status == "result_pending"
    ingest_events(session, a, [dict(base, source_key="k1", event_date=old, status="completed", home_score=1.0, away_score=0.0),
                               dict(base, source_key="k2", event_date=date.today() + timedelta(days=10), status="postponed")])
    kinds = sorted(r.kind for r in session.query(ReconciliationLog).all())
    assert kinds == ["status_changed"]  # pending -> completed is routine; postponement is logged
    ingest_events(session, a, [dict(base, source_key="k2", event_date=date.today() + timedelta(days=11), status="postponed",
                                    start_local="20:00")])
    assert "rescheduled" in {r.kind for r in session.query(ReconciliationLog).all()}


def test_collector_cadence_and_unconfigured_key(session, tmp_path, monkeypatch):
    monkeypatch.delenv("THE_ODDS_API_KEY", raising=False)
    r = collect_one(session, TheOddsAPIFree, tmp_path)
    assert r["status"] == "not_configured"
    session.add(IngestRun(source_id="the_odds_api", started_at=datetime.now(timezone.utc), status="ok",
                          finished_at=datetime.now(timezone.utc), detail={}))
    session.commit()
    assert not due(session, TheOddsAPIFree)
    assert collect_one(session, TheOddsAPIFree, tmp_path)["status"] == "skipped_recent"


def test_clubelo_ratings_only_for_known_teams(session, tmp_path):
    session.add(Team(name="Arsenal", country="England"))
    session.commit()
    a = ClubEloRatings(tmp_path)
    ensure_source(session, a)
    put(a, {"ratings_2026-12-10.csv": b"Rank,Club,Country,Level,Elo,From,To\n1,Arsenal,ENG,1,2001.5,2026-12-08,2026-12-14\n"
                                      b"2,Nowhere FC,XXX,2,1400,2026-12-08,2026-12-14\n"})
    r = ingest_clubelo_ratings(session, a)
    assert r == {"ratings": 1, "clubs_not_in_db": 1, "as_of": "2026-12-10"}
    assert session.query(TeamRating).one().rating == 2001.5
    assert ingest_clubelo_ratings(session, a)["ratings"] == 0  # idempotent


def test_new_mcp_tools(session, tmp_path):
    a = OpenFootballLeagues(tmp_path)
    ensure_source(session, a)
    t = date.today()
    base = {"sport": "football", "competition": "Serie A", "season": "2026/27", "stage": None, "start_local": None,
            "start_tz": None, "name": None, "neutral": False, "detail": None}
    ingest_events(session, a, [
        dict(base, source_key="1", event_date=t, home="X", away="Y", home_score=None, away_score=None, status="scheduled"),
        dict(base, source_key="2", event_date=t - timedelta(days=1), home="X", away="Y", home_score=2.0, away_score=1.0,
             status="completed", periods=[{"period": "H1", "home": 1.0, "away": 0.0}]),
        dict(base, source_key="3", event_date=t + timedelta(days=3), home="Y", away="X", home_score=None, away_score=None,
             status="scheduled")])
    assert T.events_on_date(session)["data"]["count"] == 1
    assert T.upcoming_fixtures(session, "Serie A", days=7)["data"]["count"] == 2
    c = T.compare_competitors(session, "X", "Y")["data"]
    assert c["head_to_head"]["tally"] == {"X": 1, "Y": 0, "draw": 0}
    rep = T.daily_report(session)["data"]
    assert rep["data_mode"] == "scheduled polling; no live data" and rep["results_last_48h"][0]["home"] == "X"
    ev = session.query(SportEvent).filter_by(source_key="2").one()
    assert T.sport_event_detail(session, ev.id)["data"]["periods"][0]["home"] == 1.0
    assert T.run_sport_model(session, "nope")["errors"]


def test_jolpica_pages_merge(tmp_path):
    from quant90.adapters.global_sources import JolpicaF1
    a = JolpicaF1(tmp_path)

    def res(n0, n1):
        return [{"position": str(i), "positionText": str(i), "points": "0", "grid": "1", "status": "Finished",
                 "Driver": {"givenName": "D", "familyName": str(i)}, "Constructor": {"name": "T"}} for i in range(n0, n1)]
    race = {"season": "2026", "round": "1", "raceName": "GP", "date": "2026-03-08", "time": "05:00:00Z",
            "Circuit": {"circuitName": "C", "Location": {"country": "X"}}}
    cal = {"MRData": {"RaceTable": {"Races": [race, dict(race, round="2", date="2099-03-15")]}}}
    p1 = {"MRData": {"total": "22", "RaceTable": {"Races": [dict(race, Results=res(1, 15))]}}}
    p2 = {"MRData": {"total": "22", "RaceTable": {"Races": [dict(race, Results=res(15, 23))]}}}
    put(a, {"2026_races.json": json.dumps(cal).encode(), "2026_results_00000.json": json.dumps(p1).encode(),
            "2026_results_00100.json": json.dumps(p2).encode()})
    ev = {e["stage"]: e for e in a.events()}
    assert len(ev["Round 1"]["results"]) == 22 and ev["Round 1"]["status"] == "completed"
    assert ev["Round 2"]["status"] == "scheduled"
