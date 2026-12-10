"""QUANT90 GLOBAL sources: fixtures, results, statistics and odds beyond the original football MVP.

Licence and access review 2026-12-10 (details in docs/09-repository-audit.md):

| Adapter               | Host                          | Licence / terms                         | Delivers                      | Latency   |
|-----------------------|-------------------------------|-----------------------------------------|-------------------------------|-----------|
| OpenFootballLeagues   | raw.githubusercontent.com     | CC0 (openfootball/football.json)        | top-5 league fixtures+results | delayed   |
| TennisCharting        | raw.githubusercontent.com     | CC BY-NC-SA 4.0 (Match Charting Project)| charted ATP/WTA matches+stats | historical|
| NFLverseTeamStats     | github.com releases           | CC BY 4.0 (nflverse)                    | team-game EPA and box stats   | delayed   |
| ClubEloRatings        | api.clubelo.com               | free API, credit clubelo.com            | daily club Elo                | delayed   |
| FootballDataCurrent   | www.football-data.co.uk       | free, credit Football-Data.co.uk        | current-season results+prices | delayed   |
| JolpicaF1             | api.jolpi.ca                  | Apache-2.0 code; free API, 4 req/s,     | F1 calendar and results       | delayed   |
|                       |                               | 500 req/h                               |                               |           |
| CricsheetRecent       | cricsheet.org                 | ODbL 1.0                                | ball-by-ball derived scores   | delayed   |
| LichessBroadcasts     | database.lichess.org          | CC0                                     | over-the-board broadcast games| delayed   |
| TheOddsAPI            | api.the-odds-api.com          | account terms; free tier 500 credits/mo | multi-bookmaker pre-match odds| snapshot  |

None of these is a live feed. "delayed" means results appear after the source publishes them
(minutes to days). Hosts outside GitHub are not reachable from the Claude build session; they are
exercised by the scheduled GitHub Actions collector, and each run records ok / blocked / failed.
"""
from __future__ import annotations

import csv
import io
import json
import os
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from quant90.adapters.base import Health, ProviderBlocked, ProviderNotConfigured, SourceMeta
from quant90.adapters.multisport import GitHubFileSource, _f, fetch
from quant90.core.provenance import utcnow


def _season_start(today: date | None = None) -> int:
    t = today or date.today()
    return t.year if t.month >= 7 else t.year - 1


# ------------------------------------------------------------------------------ football fixtures (openfootball)
OF_LEAGUES = {"en.1": "Premier League", "es.1": "La Liga", "de.1": "Bundesliga", "it.1": "Serie A", "fr.1": "Ligue 1"}
OF_TZ = {"en.1": "Europe/London", "es.1": "Europe/Madrid", "de.1": "Europe/Berlin", "it.1": "Europe/Rome",
         "fr.1": "Europe/Paris"}


class OpenFootballLeagues(GitHubFileSource):
    meta = SourceMeta(id="openfootball_leagues", name="openfootball football.json (top-5 leagues)", kind="community_dataset",
                      licence="CC0 1.0 (openfootball)", terms_status="approved",
                      url="https://github.com/openfootball/football.json", live_capable=False,
                      notes="Full-season fixture lists with kick-off times and results, maintained by volunteers. "
                            "Results can lag by days; not a live feed.", latency="delayed", min_interval_minutes=360)

    def file_list(self) -> dict[str, str]:
        out = {}
        y = _season_start()
        for start in (y - 1, y):
            tag = f"{start}-{(start + 1) % 100:02d}"
            for code in OF_LEAGUES:
                out[f"{tag}_{code}.json"] = f"https://raw.githubusercontent.com/openfootball/football.json/master/{tag}/{code}.json"
        return out

    skip_missing = True

    def events(self) -> list[dict]:
        out = []
        for name in sorted(self.manifest()):
            tag, code = name.removesuffix(".json").split("_")
            d = json.loads(self.read(name))
            for m in d.get("matches", []):
                sc = m.get("score")
                if isinstance(sc, list):  # short form: [home, away] full time
                    sc = {"ft": sc}
                ft = (sc or {}).get("ft")
                ht = (sc or {}).get("ht")
                status = "completed" if ft else "scheduled"
                src_status = (m.get("status") or "").lower()
                if src_status:
                    status = {"canceled": "cancelled", "cancelled": "cancelled", "postponed": "postponed",
                              "abandoned": "abandoned", "awarded": "completed"}.get(src_status, src_status)
                ev = {"sport": "football", "competition": OF_LEAGUES[code], "season": tag.replace("-", "/"),
                      "stage": m.get("round"), "event_date": date.fromisoformat(m["date"]),
                      "start_local": m.get("time"), "start_tz": OF_TZ[code] if m.get("time") else None, "name": None,
                      "home": m["team1"], "away": m["team2"], "home_score": float(ft[0]) if ft else None,
                      "away_score": float(ft[1]) if ft else None, "status": status, "neutral": False,
                      "source_key": f"{tag}|{code}|{m['date']}|{m['team1']}|{m['team2']}",
                      "detail": {"league_code": code}}
                if ht:
                    ev["periods"] = [{"period": "H1", "seq": 1, "home": float(ht[0]), "away": float(ht[1])}]
                    if ft:
                        ev["periods"].append({"period": "H2", "seq": 2, "home": float(ft[0] - ht[0]),
                                              "away": float(ft[1] - ht[1])})
                out.append(ev)
        return out


# ------------------------------------------------------------------------------ tennis (Match Charting Project)
MCP_STATS = ("serve_pts", "aces", "dfs", "first_in", "first_won", "second_in", "second_won", "bk_pts", "bp_saved",
             "return_pts", "return_pts_won", "winners", "unforced")


def tennis_score_from_points(points: list[dict], best_of: int) -> dict:
    """Derive set scores and the winner from a charted point sequence.

    Each row: Set1, Set2, Gm1, Gm2 (state BEFORE the point) and PtWinner (1/2). The last point of a set
    always wins a game, so a completed set's games are the state before its last point plus one game
    for that point's winner. The match counts as complete only if the winner reached the required
    number of sets; otherwise (retirement, partial chart) no winner is recorded.
    """
    sets: list[list[int]] = []
    last_by_set: dict[int, dict] = {}
    for p in points:
        k = int(p["Set1"]) + int(p["Set2"])
        last_by_set[k] = p
    for k in sorted(last_by_set):
        p = last_by_set[k]
        g = [int(p["Gm1"]), int(p["Gm2"])]
        w = int(p["PtWinner"]) - 1
        g[w] += 1
        sets.append(g)
    won = [sum(1 for g in sets if g[0] > g[1]), sum(1 for g in sets if g[1] > g[0])]
    need = best_of // 2 + 1
    final_ok = bool(sets) and (lambda g: max(g) >= 6 and (abs(g[0] - g[1]) >= 2 or max(g) == 7) or max(g) >= 7)(sets[-1])
    complete = max(won) == need and final_ok
    return {"sets": sets, "sets_won": won, "complete": complete,
            "winner": (1 if won[0] > won[1] else 2) if complete else None}


MCP_BASE = "https://raw.githubusercontent.com/JeffSackmann/tennis_MatchChartingProject/master"


class TennisCharting(GitHubFileSource):
    meta = SourceMeta(id="tennis_mcp", name="Tennis Abstract Match Charting Project", kind="community_dataset",
                      licence="CC BY-NC-SA 4.0 (Tennis Abstract Match Charting Project); non-commercial research only",
                      terms_status="approved_noncommercial", url="https://github.com/JeffSackmann/tennis_MatchChartingProject",
                      live_capable=False,
                      notes="Crowd-charted professional matches with serve/return statistics. A sample of matches, "
                            "not every tour match. Coverage grows as volunteers chart.", latency="historical",
                      min_interval_minutes=1440)
    files = {f"{g}-{part}.csv": f"{MCP_BASE}/charting-{g}-{part}.csv" for g in ("m", "w")
             for part in ("matches", "stats-Overview", "points-2020s")}

    def events(self) -> list[dict]:
        out = []
        for g, tour in (("m", "ATP"), ("w", "WTA")):
            if f"{g}-matches.csv" not in self.manifest():
                continue
            pts: dict[str, list] = {}
            for r in csv.DictReader(io.StringIO(self.read(f"{g}-points-2020s.csv").decode("utf-8", "replace"))):
                pts.setdefault(r["match_id"], []).append(r)
            stats: dict[str, list] = {}
            for r in csv.DictReader(io.StringIO(self.read(f"{g}-stats-Overview.csv").decode("utf-8", "replace"))):
                if r["set"] == "Total":
                    stats.setdefault(r["match_id"], []).append(r)
            for r in csv.DictReader(io.StringIO(self.read(f"{g}-matches.csv").decode("utf-8", "replace"))):
                mid = r["match_id"]
                if mid not in pts:  # only the 2020s point files are synced; older matches have no derivable score
                    continue
                try:
                    d = datetime.strptime(r["Date"], "%Y%m%d").date()
                    best_of = int(r["Best of"] or 3)
                except ValueError:
                    continue
                sc = tennis_score_from_points(pts[mid], best_of)
                p1, p2 = r["Player 1"], r["Player 2"]
                ev = {"sport": "tennis", "competition": f"{tour} charted", "season": str(d.year), "stage": r["Round"],
                      "event_date": d, "start_local": r["Time"] or None, "start_tz": None, "name": r["Tournament"],
                      "home": p1, "away": p2, "home_score": float(sc["sets_won"][0]) if sc["complete"] else None,
                      "away_score": float(sc["sets_won"][1]) if sc["complete"] else None,
                      "status": "completed" if sc["complete"] else "incomplete", "neutral": True, "source_key": mid,
                      "detail": {"surface": r["Surface"] or None, "best_of": best_of, "tournament": r["Tournament"],
                                 "winner": {1: p1, 2: p2}.get(sc["winner"]), "hands": [r["Pl 1 hand"], r["Pl 2 hand"]],
                                 "note": "First-listed player stored as 'home'; tennis has no home side."},
                      "periods": [{"period": f"S{i + 1}", "seq": i + 1, "home": float(s[0]), "away": float(s[1])}
                                  for i, s in enumerate(sc["sets"])],
                      "athletes": [{"name": p1, "source_key": f"{tour}|{p1}"}, {"name": p2, "source_key": f"{tour}|{p2}"}],
                      "stats": []}
                for srow in stats.get(mid, []):
                    side = "home" if srow["player"] == p1 else ("away" if srow["player"] == p2 else None)
                    for k in MCP_STATS:
                        ev["stats"].append({"entity_kind": "athlete", "entity": srow["player"], "side": side, "stat": k,
                                            "value": _f(srow.get(k))})
                out.append(ev)
        return out


# ------------------------------------------------------------------------------ NFL team-game statistics
NFL_STATS = ("attempts", "carries", "passing_epa", "rushing_epa", "passing_yards", "rushing_yards", "sacks_suffered",
             "passing_interceptions", "fumbles_lost_total", "passing_first_downs", "rushing_first_downs", "penalties")


class NFLverseTeamStats(GitHubFileSource):
    """Team-game box scores and EPA from nflverse, attached to the same game ids as the nflverse schedule."""
    meta = SourceMeta(id="nflverse_team_stats", name="nflverse team weekly stats (EPA)", kind="dataset",
                      licence="CC BY 4.0 (nflverse)", terms_status="approved",
                      url="https://github.com/nflverse/nflverse-data/releases/tag/stats_team", live_capable=False,
                      notes="Team offensive/defensive EPA and box stats per game, 1999-present. Updated by nflverse after games.",
                      latency="delayed", min_interval_minutes=720)
    first, schedule_source = 1999, "nflverse"

    def file_list(self) -> dict[str, str]:
        last = _season_start() if date.today().month >= 9 else _season_start()
        return {f"stats_team_week_{y}.csv": f"https://github.com/nflverse/nflverse-data/releases/download/stats_team/"
                f"stats_team_week_{y}.csv" for y in range(self.first, last + 1)}

    def team_rows(self) -> list[dict]:
        out = []
        for name in sorted(self.manifest()):
            out += list(csv.DictReader(io.StringIO(self.read(name).decode("utf-8"))))
        return out

    def events(self) -> list[dict]:
        return []  # stats are attached to nflverse schedule events by ingest_team_stats()


# ------------------------------------------------------------------------------ ClubElo
def classify_failure(detail: str) -> str:
    """Name the failure class of a fetch error so a log reader can tell network from provider problems."""
    d = detail.lower()
    if "timed out" in d or "timeout" in d or "connection reset" in d or "connection refused" in d \
            or "upstream connect error" in d or ("503" in d and "upstream" in d):
        return "network_unreachable (no HTTP response from the server; not a rate limit)"
    if "429" in d:
        return "rate_limited (HTTP 429)"
    if "403" in d:
        return "forbidden (HTTP 403: host not allowed by the network policy or refused by the server)"
    return "provider_error"


class ClubEloRatings(GitHubFileSource):
    meta = SourceMeta(id="clubelo", name="ClubElo", kind="api", licence="Free API; credit clubelo.com",
                      terms_status="approved", url="http://api.clubelo.com", live_capable=False,
                      notes="Daily Elo rating of every European club and its fixtures list with ClubElo win probabilities.",
                      latency="delayed", min_interval_minutes=1440)
    timeout, retries = 45, 2  # the API is slow at times; fail fast rather than hold the whole collector

    def sync(self) -> dict:
        """Fetch ratings first, then fixtures; stop at the first connection-level failure.

        Diagnosis 2026-12-10: api.clubelo.com (37.128.134.74) did not complete a TCP connection from
        GitHub's runners, from the build session's egress proxy (port 80 and 443, connect timeout) or
        from a third, separate fetcher. A server that is up but rate-limiting answers with an HTTP
        status; a connect timeout means no HTTP exchange happened at all, so retrying faster or more
        often cannot help and the second file is not attempted. The error says which case it was.
        """
        try:
            return super().sync()
        except ProviderBlocked as exc:
            raise ProviderBlocked(f"{classify_failure(str(exc))}: {exc}") from exc

    def file_list(self) -> dict[str, str]:
        return {f"ratings_{date.today():%Y-%m-%d}.csv": f"http://api.clubelo.com/{date.today():%Y-%m-%d}",
                "fixtures.csv": "http://api.clubelo.com/Fixtures"}

    def ratings(self) -> list[dict]:
        names = sorted(n for n in self.manifest() if n.startswith("ratings_"))
        if not names:
            return []
        rows = list(csv.DictReader(io.StringIO(self.read(names[-1]).decode("utf-8"))))
        return [{"club": r["Club"], "country": r["Country"], "level": r.get("Level"), "elo": _f(r["Elo"]),
                 "from": r["From"], "to": r["To"]} for r in rows]

    def events(self) -> list[dict]:
        """ClubElo's upcoming fixtures with its published probabilities (stored as a third-party forecast)."""
        if "fixtures.csv" not in self.manifest():
            return []
        out = []
        for r in csv.DictReader(io.StringIO(self.read("fixtures.csv").decode("utf-8"))):
            # Columns: Date, Country, Home, Away, GD<-5 ... GD>5, R:0-0 ... (probabilities by goal difference/result)
            gd_cols = [c for c in r if c.startswith("GD")]
            ph = sum(_f(r[c]) or 0 for c in gd_cols if c in ("GD=1", "GD=2", "GD=3", "GD=4", "GD=5", "GD>5"))
            pd_ = _f(r.get("GD=0"))
            out.append({"sport": "football", "competition": f"ClubElo {r['Country']}", "season": r["Date"][:4],
                        "stage": None, "event_date": date.fromisoformat(r["Date"]), "start_local": None, "start_tz": None,
                        "name": None, "home": r["Home"], "away": r["Away"], "home_score": None, "away_score": None,
                        "status": "scheduled", "neutral": False, "source_key": f"{r['Date']}|{r['Home']}|{r['Away']}",
                        "detail": {"country": r["Country"]},
                        "forecast": {"model": "clubelo", "prob_home": ph,
                                     "detail": {"prob_draw": pd_, "prob_away": None if pd_ is None else max(0.0, 1 - ph - pd_)}}})
        return out


# ------------------------------------------------------------------------------ Football-Data current season
class FootballDataCurrent(GitHubFileSource):
    """Current and previous season files from Football-Data.co.uk, cached in the same folder and manifest format
    the football ingest already reads (data/raw/football_data_uk)."""
    meta = SourceMeta(id="football_data_current", name="Football-Data.co.uk current season", kind="dataset",
                      licence="Free; credit Football-Data.co.uk", terms_status="approved",
                      url="https://www.football-data.co.uk", live_capable=False,
                      notes="Results, match stats and pre-match/closing prices; updated about twice a week.",
                      latency="delayed", min_interval_minutes=720)

    def events(self) -> list[dict]:
        return []  # loaded by the football pipeline (fixture/price tables), not the sport_event layer


# ------------------------------------------------------------------------------ F1 (Jolpica, Ergast-compatible)
class JolpicaF1(GitHubFileSource):
    meta = SourceMeta(id="jolpica_f1", name="Jolpica F1 API (Ergast-compatible)", kind="api",
                      licence="Apache-2.0 (code); free API with published rate limits", terms_status="approved",
                      url="https://api.jolpi.ca/ergast/f1", live_capable=False,
                      notes="Current-season calendar and results; updated after sessions. Limits: 4 req/s, 500 req/h.",
                      latency="delayed", min_interval_minutes=360)

    PAGE = 100  # the API caps `limit` at 100 rows per request

    def file_list(self) -> dict[str, str]:
        y = date.today().year
        b = "https://api.jolpi.ca/ergast/f1"
        return {f"{s}_races.json": f"{b}/{s}.json?limit=100" for s in (y, y + 1)}

    def sync(self) -> dict:
        """Calendars via the base sync, then the season's results page by page (offset), 0.5 s apart."""
        import time as _time
        res = super().sync()
        y = date.today().year
        man = self.manifest()
        offset, pages = 0, 0
        while True:
            url = f"https://api.jolpi.ca/ergast/f1/{y}/results.json?limit={self.PAGE}&offset={offset}"
            body = fetch(url, timeout=self.timeout, retries=self.retries)
            name = f"{y}_results_{offset:05d}.json"
            (self.dir / name).write_bytes(body)
            man[name] = {"file": name, "url": url, "sha256": __import__("hashlib").sha256(body).hexdigest(),
                         "bytes": str(len(body)), "retrieved_at": utcnow().isoformat()}
            pages += 1
            total = int(json.loads(body)["MRData"]["total"])
            offset += self.PAGE
            if offset >= total or pages >= 20:
                break
            _time.sleep(0.5)
        for stale in [n for n in man if "_results_" in n and int(n.rsplit("_", 1)[1][:5]) >= offset]:
            man.pop(stale)
        with self.manifest_path.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["file", "url", "sha256", "bytes", "retrieved_at"])
            w.writeheader()
            w.writerows(man.values())
        return res | {"result_pages": pages}

    def events(self) -> list[dict]:
        man = self.manifest()
        results: dict[tuple, list] = {}
        for name in sorted(man):
            if "_results" in name:  # pages may split one race's classification; merge by (season, round)
                for race in json.loads(self.read(name))["MRData"]["RaceTable"]["Races"]:
                    results.setdefault((race["season"], race["round"]), []).extend(race.get("Results", []))
        out = []
        for name in sorted(man):
            if not name.endswith("_races.json"):
                continue
            for race in json.loads(self.read(name))["MRData"]["RaceTable"]["Races"]:
                res = results.get((race["season"], race["round"]), [])
                out.append({"sport": "motorsport", "competition": "Formula 1", "season": race["season"],
                            "stage": f"Round {race['round']}", "event_date": date.fromisoformat(race["date"]),
                            "start_local": race.get("time"), "start_tz": "UTC" if race.get("time") else None,
                            "name": race["raceName"], "home": None, "away": None, "home_score": None, "away_score": None,
                            "status": "completed" if res else "scheduled", "neutral": True,
                            "source_key": f"{race['season']}-{race['round']}",
                            "detail": {"circuit": race["Circuit"]["circuitName"],
                                       "country": race["Circuit"]["Location"].get("country")},
                            "results": [{"competitor": f"{r['Driver']['givenName']} {r['Driver']['familyName']}",
                                         "team": r["Constructor"]["name"], "position": int(r["position"]),
                                         "position_text": r["positionText"], "grid": int(r["grid"]) if r.get("grid") else None,
                                         "points": _f(r.get("points")), "status_text": r.get("status")} for r in res]})
        return out


# ------------------------------------------------------------------------------ cricket (Cricsheet)
def cricsheet_match(doc: dict, key: str) -> dict:
    info = doc["info"]
    teams = info["teams"]
    innings = []
    for inn in doc.get("innings", []):
        runs = wk = balls = 0
        for ov in inn.get("overs", []):
            for dl in ov.get("deliveries", []):
                runs += dl["runs"]["total"]
                wk += len(dl.get("wickets", []))
                if not dl.get("extras", {}).keys() & {"wides", "noballs"}:
                    balls += 1
        innings.append({"team": inn["team"], "runs": runs, "wickets": wk, "balls": balls,
                        "super_over": bool(inn.get("super_over"))})
    out = info.get("outcome", {})
    tot = {t: sum(i["runs"] for i in innings if i["team"] == t and not i["super_over"]) for t in teams}
    status = "completed" if ("winner" in out or out.get("result") in ("draw", "tie")) else \
        ("abandoned" if out.get("result") == "no result" else "unknown")
    return {"sport": "cricket", "competition": (info.get("event") or {}).get("name") or info.get("match_type", "cricket"),
            "season": str(info.get("season", info["dates"][0][:4])), "stage": info.get("match_type"),
            "event_date": date.fromisoformat(info["dates"][0]), "start_local": None, "start_tz": None,
            "name": (info.get("event") or {}).get("name"), "home": teams[0], "away": teams[1],
            "home_score": float(tot[teams[0]]), "away_score": float(tot[teams[1]]), "status": status,
            "neutral": True, "source_key": key,
            "detail": {"match_type": info.get("match_type"), "gender": info.get("gender"), "venue": info.get("venue"),
                       "winner": out.get("winner"), "by": out.get("by"), "result": out.get("result"),
                       "method": out.get("method"), "note": "Scores are total runs; first-listed team stored as 'home'."},
            "periods": [{"period": f"inn{i + 1}", "seq": i + 1,
                         "home": float(x["runs"]) if x["team"] == teams[0] else None,
                         "away": float(x["runs"]) if x["team"] == teams[1] else None} for i, x in enumerate(innings)],
            "stats": [{"entity_kind": "team", "entity": x["team"], "side": "home" if x["team"] == teams[0] else "away",
                       "stat": f"inn{i + 1}_{k}", "value": float(x[k])} for i, x in enumerate(innings)
                      for k in ("runs", "wickets", "balls")]}


class CricsheetRecent(GitHubFileSource):
    meta = SourceMeta(id="cricsheet", name="Cricsheet (recently played)", kind="dataset", licence="ODbL 1.0 (Cricsheet)",
                      terms_status="approved", url="https://cricsheet.org", live_capable=False,
                      notes="Ball-by-ball data for international and major league cricket, published days after a match.",
                      latency="delayed", min_interval_minutes=1440)
    files = {"recently_played_30_json.zip": "https://cricsheet.org/downloads/recently_played_30_json.zip"}

    def events(self) -> list[dict]:
        out = []
        for name in sorted(self.manifest()):
            z = zipfile.ZipFile(io.BytesIO(self.read(name)))
            for n in z.namelist():
                if n.endswith(".json"):
                    try:
                        out.append(cricsheet_match(json.loads(z.read(n)), n.removesuffix(".json")))
                    except (KeyError, ValueError, IndexError):
                        continue
        return out


# ------------------------------------------------------------------------------ chess (Lichess broadcasts)
def pgn_headers(text: str) -> list[dict]:
    games, cur = [], {}
    for line in text.splitlines():
        if line.startswith("[") and line.endswith("]") and " " in line:
            k, v = line[1:-1].split(" ", 1)
            cur[k] = v.strip().strip('"')
        elif cur and line.strip() == "" and "Result" in cur:
            games.append(cur)
            cur = {}
    if cur and "Result" in cur:
        games.append(cur)
    return games


class LichessBroadcasts(GitHubFileSource):
    meta = SourceMeta(id="lichess_broadcasts", name="Lichess open database: broadcasts", kind="dataset", licence="CC0 (Lichess)",
                      terms_status="approved", url="https://database.lichess.org", live_capable=False,
                      notes="Monthly export of over-the-board tournament games relayed on Lichess. Published after month end.",
                      latency="delayed", min_interval_minutes=1440)

    def file_list(self) -> dict[str, str]:
        first = date.today().replace(day=1)
        prev = (first - timedelta(days=1)).replace(day=1)
        return {f"broadcast_{prev:%Y-%m}.pgn.zst":
                f"https://database.lichess.org/broadcast/lichess_db_broadcast_{prev:%Y-%m}.pgn.zst"}

    def events(self) -> list[dict]:
        try:
            import zstandard
        except ImportError as exc:  # optional dependency
            raise ProviderBlocked("zstandard is not installed") from exc
        out = []
        for name in sorted(self.manifest()):
            raw = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(self.read(name))).read()
            for g in pgn_headers(raw.decode("utf-8", "replace")):
                res = g.get("Result")
                score = {"1-0": (1.0, 0.0), "0-1": (0.0, 1.0), "1/2-1/2": (0.5, 0.5)}.get(res)
                try:
                    d = date.fromisoformat(g.get("UTCDate", g.get("Date", "")).replace(".", "-"))
                except ValueError:
                    continue
                key = g.get("GameURL") or g.get("Site") or f"{g.get('Event')}|{g.get('Round')}|{g.get('White')}|{g.get('Black')}"
                out.append({"sport": "chess", "competition": g.get("Event", "broadcast")[:80], "season": str(d.year),
                            "stage": g.get("Round"), "event_date": d, "start_local": g.get("UTCTime"),
                            "start_tz": "UTC" if g.get("UTCTime") else None, "name": g.get("BroadcastName"),
                            "home": g.get("White"), "away": g.get("Black"),
                            "home_score": score[0] if score else None, "away_score": score[1] if score else None,
                            "status": "completed" if score else "unknown", "neutral": True, "source_key": key[:120],
                            "detail": {"white_elo": _f(g.get("WhiteElo")), "black_elo": _f(g.get("BlackElo")),
                                       "time_control": g.get("TimeControl"), "note": "White stored as 'home'."}})
        return out


# ------------------------------------------------------------------------------ odds (The Odds API, free tier)
ODDS_SPORTS = ["soccer_epl", "soccer_spain_la_liga", "soccer_germany_bundesliga", "soccer_italy_serie_a",
               "soccer_france_ligue_one", "soccer_uefa_champs_league"]
ODDS_SPORT_MAP = {"soccer_epl": ("football", "Premier League"), "soccer_spain_la_liga": ("football", "La Liga"),
                  "soccer_germany_bundesliga": ("football", "Bundesliga"), "soccer_italy_serie_a": ("football", "Serie A"),
                  "soccer_france_ligue_one": ("football", "Ligue 1"),
                  "soccer_uefa_champs_league": ("football", "UEFA Champions League"),
                  "basketball_nba": ("basketball", "NBA"), "americanfootball_nfl": ("american_football", "NFL"),
                  "icehockey_nhl": ("ice_hockey", "NHL"), "baseball_mlb": ("baseball", "MLB")}


def odds_api_events(payload: list[dict], captured_at: datetime) -> list[dict]:
    out = []
    for e in payload:
        sport, comp = ODDS_SPORT_MAP.get(e["sport_key"], (e["sport_key"].split("_")[0], e.get("sport_title", e["sport_key"])))
        start = datetime.fromisoformat(e["commence_time"].replace("Z", "+00:00"))
        prices = []
        for bm in e.get("bookmakers", []):
            for mk in bm.get("markets", []):
                for o in mk.get("outcomes", []):
                    sel = "home" if o["name"] == e["home_team"] else "away" if o["name"] == e["away_team"] else \
                        ("draw" if o["name"] == "Draw" else o["name"])
                    prices.append({"bookmaker": bm["key"], "market": mk["key"], "selection": sel, "line": o.get("point"),
                                   "odds_decimal": float(o["price"]), "captured_at": captured_at,
                                   "bookmaker_updated_at": datetime.fromisoformat(
                                       (mk.get("last_update") or bm["last_update"]).replace("Z", "+00:00"))})
        out.append({"sport": sport, "competition": comp, "season": str(start.year), "stage": None,
                    "event_date": start.date(), "start_local": start.strftime("%H:%M"), "start_tz": "UTC", "name": None,
                    "home": e["home_team"], "away": e["away_team"], "home_score": None, "away_score": None,
                    "status": "scheduled" if start > captured_at else "in_progress", "neutral": False,
                    "source_key": e["id"], "detail": {"odds_api_sport": e["sport_key"]}, "prices": prices})
    return out


class TheOddsAPIFree:
    """Pre-match odds snapshots on The Odds API free tier. Only runs when THE_ODDS_API_KEY is set.

    Budget: each /odds call costs (markets x regions) credits. Defaults: h2h, region eu, 6 competitions
    -> 6 credits per poll. The adapter reads x-requests-remaining from every response and stops when it
    falls below QUANT90_ODDS_RESERVE (default 50), so the free 500/month cap is never exceeded.
    """
    meta = SourceMeta(id="the_odds_api", name="The Odds API v4 (free tier)", kind="api",
                      licence="The Odds API terms; free tier 500 credits/month; research use", terms_status="key_required",
                      url="https://api.the-odds-api.com/v4", live_capable=False,
                      notes="Pre-match prices from many bookmakers, captured at each poll (snapshots, not a tick feed).",
                      latency="snapshot", min_interval_minutes=720)
    env_key = "THE_ODDS_API_KEY"

    def __init__(self, root: Path):
        self.dir = Path(root) / "raw" / self.meta.id
        self.last_quota: dict = {}

    def key(self) -> str:
        k = os.environ.get(self.env_key, "")
        if not k:
            raise ProviderNotConfigured(f"{self.env_key} is not set")
        return k

    def manifest(self) -> dict:
        return {"api": {}}  # live API, no files; events() raises ProviderNotConfigured without a key

    def health(self) -> Health:
        if not os.environ.get(self.env_key):
            return Health(self.meta.id, "not_configured", detail=f"{self.env_key} not set")
        return Health(self.meta.id, "configured", detail="key present (value never logged)")

    def sync(self) -> dict:
        self.key()
        return {"note": "fetched during events()"}

    def events(self) -> list[dict]:
        import urllib.request
        key = self.key()
        sports = [s for s in os.environ.get("QUANT90_ODDS_SPORTS", ",".join(ODDS_SPORTS)).split(",") if s]
        reserve = int(os.environ.get("QUANT90_ODDS_RESERVE", "50"))
        regions = os.environ.get("QUANT90_ODDS_REGIONS", "eu")
        markets = os.environ.get("QUANT90_ODDS_MARKETS", "h2h")
        out, calls = [], 0
        for sp in sports:
            if self.last_quota.get("remaining") is not None and int(self.last_quota["remaining"]) < reserve:
                break
            url = (f"{self.meta.url}/sports/{sp}/odds?apiKey={key}&regions={regions}&markets={markets}"
                   "&oddsFormat=decimal&dateFormat=iso")
            req = urllib.request.Request(url, headers={"User-Agent": "quant90-research/0.1"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310
                    body = json.loads(r.read())
                    self.last_quota = {"remaining": r.headers.get("x-requests-remaining"),
                                       "used": r.headers.get("x-requests-used"), "last_cost": r.headers.get("x-requests-last")}
            except Exception as exc:  # noqa: BLE001  never include the URL: it carries the key
                raise ProviderBlocked(f"the_odds_api {sp}: {type(exc).__name__}") from None
            calls += 1
            out += odds_api_events(body, utcnow())
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "quota.json").write_text(json.dumps({"checked_at": utcnow().isoformat(), "calls": calls, **self.last_quota}))
        return out


GLOBAL_SOURCES = [OpenFootballLeagues, TennisCharting, ClubEloRatings, JolpicaF1, CricsheetRecent, LichessBroadcasts]
