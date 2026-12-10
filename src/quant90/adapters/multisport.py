"""Free, licensed multi-sport sources distributed through GitHub.

Each adapter downloads files from the publisher's own GitHub repository or release, records a
SHA-256 manifest, and parses them into neutral event dicts. Licences were checked on 2026-12-10:

| Source                         | Sport(s)                 | Licence                         | Freshness            |
|--------------------------------|--------------------------|---------------------------------|----------------------|
| nflverse/nflverse-data         | NFL schedule, results,   | CC BY 4.0                       | updated daily by     |
|   (release 'schedules')        | closing lines            |                                 | nflverse; historical |
| f1db/f1db (latest release)     | Formula 1 races, results | CC BY 4.0                       | after each race      |
| chadwickbureau/retrosheet      | MLB game logs            | Retrosheet notice (free, credit)| season-end releases  |
| fivethirtyeight/data nba-elo   | NBA games 1946-2015 and  | CC BY 4.0                       | frozen (2015)        |
|                                | 538 Elo forecasts        |                                 |                      |
| martj42/international_results  | Men's international      | CC0 1.0                         | updated by maintainer|
|                                | football                 |                                 |                      |

Checked and NOT used: JeffSackmann tennis repositories (not reachable from GitHub any more);
Tennismylife TML-Database (no licence; data partly from the ATP site); nflverse/nfldata (no licence
file; nflverse-data release used instead). No licensed free source was found for NHL, cricket
(Cricsheet is ODbL but hosted outside GitHub; its host is not reachable from this build
environment), tennis or MMA. They stay 'missing' in coverage rather than scraped.
"""
from __future__ import annotations

import csv
import hashlib
import io
import time
import urllib.request
import zipfile
from datetime import date, datetime
from pathlib import Path

from quant90.adapters.base import Adapter, Health, ProviderBlocked, SourceMeta
from quant90.core.odds import american_to_decimal
from quant90.core.provenance import utcnow

RETRIES = 3


def fetch(url: str, timeout: int = 120, retries: int = RETRIES) -> bytes:
    """GET with exponential backoff. Raises ProviderBlocked after the last attempt; never substitutes data."""
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "quant90-research/0.1"})
            with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed https hosts)
                return r.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
            if getattr(exc, "code", None) in (401, 403, 404, 410):
                break  # permanent: retrying will not help and wastes the provider's quota
            time.sleep(2 ** i)
    raise ProviderBlocked(f"{url}: {last}")


class GitHubFileSource(Adapter):
    """Base: a set of files with a manifest (file, url, sha256, bytes, retrieved_at)."""
    files: dict[str, str] = {}  # local name -> url
    skip_missing = False  # True: a 404 for one file (not published yet) is recorded and skipped
    timeout = 120  # seconds per request
    retries = RETRIES

    def __init__(self, root: Path):
        self.dir = Path(root) / "raw" / self.meta.id
        self.manifest_path = self.dir / "MANIFEST.csv"

    def manifest(self) -> dict[str, dict]:
        if not self.manifest_path.exists():
            return {}
        return {r["file"]: r for r in csv.DictReader(self.manifest_path.open())}

    def file_list(self) -> dict[str, str]:
        return dict(self.files)

    def sync(self) -> dict:
        self.dir.mkdir(parents=True, exist_ok=True)
        man = self.manifest()
        changed = 0
        missing = []
        for name, url in self.file_list().items():
            try:
                body = fetch(url, timeout=self.timeout, retries=self.retries)
            except ProviderBlocked as exc:
                if self.skip_missing and "404" in str(exc):
                    missing.append(name)
                    continue
                raise
            sha = hashlib.sha256(body).hexdigest()
            if man.get(name, {}).get("sha256") != sha:
                changed += 1
            (self.dir / name).write_bytes(body)
            man[name] = {"file": name, "url": url, "sha256": sha, "bytes": str(len(body)), "retrieved_at": utcnow().isoformat()}
        with self.manifest_path.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["file", "url", "sha256", "bytes", "retrieved_at"])
            w.writeheader()
            w.writerows(man.values())
        return {"files": len(man), "changed": changed, **({"not_published": missing} if missing else {})}

    def read(self, name: str) -> bytes:
        p = self.dir / name
        row = self.manifest().get(name)
        raw = p.read_bytes()
        if row and hashlib.sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError(f"checksum mismatch: {p}")
        return raw

    def retrieved_at(self, name: str) -> datetime:
        row = self.manifest().get(name)
        return datetime.fromisoformat(row["retrieved_at"]) if row else utcnow()

    def health(self) -> Health:
        man = self.manifest()
        if not man:
            return Health(self.meta.id, "not_synced", detail=str(self.dir))
        last = max(r["retrieved_at"] for r in man.values())
        return Health(self.meta.id, "ok", detail=f"{len(man)} files, last retrieved {last}")

    def events(self) -> list[dict]:
        raise NotImplementedError


def _f(v):
    try:
        return None if v in ("", "NA", None) else float(v)
    except ValueError:
        return None


# ------------------------------------------------------------------------------ NFL
class NFLverseSchedules(GitHubFileSource):
    meta = SourceMeta(id="nflverse", name="nflverse schedules (nflverse-data)", kind="dataset", licence="CC BY 4.0 (nflverse)",
                      terms_status="approved", url="https://github.com/nflverse/nflverse-data/releases/tag/schedules",
                      live_capable=False, notes="NFL schedule 1999-present with results and closing spread, total and moneylines. "
                                                "Refreshed by nflverse; not a live feed.",
                      latency="delayed", min_interval_minutes=720)
    files = {"games.csv": "https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv"}
    LINE_NOTE = ("Closing line as published by nflverse; no capture time. Spread stored from the home side "
                 "(nflverse spread_line > 0 means the home team was favoured).")

    def events(self) -> list[dict]:
        out = []
        got = self.retrieved_at("games.csv")
        rows = csv.DictReader(io.StringIO(self.read("games.csv").decode("utf-8")))
        for r in rows:
            hs, as_ = _f(r["home_score"]), _f(r["away_score"])
            lines = []
            ml_h, ml_a = _f(r.get("home_moneyline")), _f(r.get("away_moneyline"))
            if ml_h and ml_a:
                lines += [("moneyline", "home", None, ml_h), ("moneyline", "away", None, ml_a)]
            sp = _f(r.get("spread_line"))
            if sp is not None:
                lines += [("spread", "home", -sp, _f(r.get("home_spread_odds"))), ("spread", "away", sp, _f(r.get("away_spread_odds")))]
            tl = _f(r.get("total_line"))
            if tl is not None:
                lines += [("total", "over", tl, _f(r.get("over_odds"))), ("total", "under", tl, _f(r.get("under_odds")))]
            done = hs is not None and as_ is not None
            if done:
                phase, note = "closing", self.LINE_NOTE
            else:  # upcoming game: the line is whatever nflverse held when we downloaded it
                phase = f"snapshot_{got:%Y-%m-%d}"
                note = (f"Line held by nflverse at retrieval {got:%Y-%m-%d %H:%M} UTC; not a closing line, may move. "
                        "Spread stored from the home side.")
            out.append({"sport": "american_football", "competition": "NFL", "season": r["season"], "stage": r["game_type"],
                        "event_date": date.fromisoformat(r["gameday"]), "start_local": r["gametime"] or None,
                        "start_tz": "America/New_York" if r["gametime"] else None, "name": f"Week {r['week']}",
                        "home": r["home_team"], "away": r["away_team"], "home_score": hs, "away_score": as_,
                        "status": "completed" if done else "scheduled",
                        "neutral": r["location"] == "Neutral", "source_key": r["game_id"],
                        "detail": {"overtime": r.get("overtime"), "roof": r.get("roof"), "stadium": r.get("stadium"),
                                   "referee": r.get("referee") or None},
                        "lines": [{"market": m, "selection": s, "line": ln,
                                   "odds_american": am, "odds_decimal": american_to_decimal(am) if am else None,
                                   "phase": phase, "capture_note": note} for m, s, ln, am in lines]})
        return out


# ------------------------------------------------------------------------------ F1
class F1DB(GitHubFileSource):
    meta = SourceMeta(id="f1db", name="F1DB", kind="dataset", licence="CC BY 4.0 (F1DB, f1db.com)", terms_status="approved",
                      url="https://github.com/f1db/f1db", live_capable=False,
                      notes="Formula 1 championship races and classifications 1950-present. Released after race weekends.",
                      latency="delayed", min_interval_minutes=1440)
    files = {"f1db-csv.zip": "https://github.com/f1db/f1db/releases/latest/download/f1db-csv.zip"}

    def _table(self, z: zipfile.ZipFile, name: str) -> list[dict]:
        return list(csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8")))

    def events(self) -> list[dict]:
        z = zipfile.ZipFile(io.BytesIO(self.read("f1db-csv.zip")))
        gps = {g["id"]: g for g in self._table(z, "f1db-grands-prix.csv")}
        drivers = {d["id"]: d["name"] for d in self._table(z, "f1db-drivers.csv")}
        teams = {c["id"]: c["name"] for c in self._table(z, "f1db-constructors.csv")}
        results: dict[str, list] = {}
        for r in self._table(z, "f1db-races-race-results.csv"):
            results.setdefault(r["raceId"], []).append(r)
        out = []
        for race in self._table(z, "f1db-races.csv"):
            res = results.get(race["id"], [])
            gp = gps.get(race["grandPrixId"], {})
            out.append({"sport": "motorsport", "competition": "Formula 1", "season": race["year"], "stage": f"Round {race['round']}",
                        "event_date": date.fromisoformat(race["date"]), "start_local": race.get("time") or None,
                        "start_tz": "UTC" if race.get("time") else None, "name": gp.get("fullName") or race["officialName"],
                        "home": None, "away": None, "home_score": None, "away_score": None,
                        "status": "completed" if res else "scheduled", "neutral": True, "source_key": race["id"],
                        "detail": {"circuit": race["circuitId"], "laps": race.get("laps")},
                        "results": [{"competitor": drivers.get(r["driverId"], r["driverId"]), "team": teams.get(r["constructorId"]),
                                     "position": int(r["positionNumber"]) if r["positionNumber"] else None,
                                     "position_text": r["positionText"], "grid": int(r["gridPositionNumber"]) if r["gridPositionNumber"] else None,
                                     "points": _f(r["points"]), "status_text": r.get("reasonRetired") or None} for r in res]})
        return out


# ------------------------------------------------------------------------------ MLB
class RetrosheetGameLogs(GitHubFileSource):
    meta = SourceMeta(id="retrosheet", name="Retrosheet game logs (Chadwick Bureau mirror)", kind="dataset",
                      licence="Free; 'The information used here was obtained free of charge from and is copyrighted by "
                              "Retrosheet. Interested parties may contact Retrosheet at www.retrosheet.org.'",
                      terms_status="approved", url="https://github.com/chadwickbureau/retrosheet", live_capable=False,
                      notes="MLB regular-season game logs. Released after each season; the current season is not included.",
                      latency="historical", min_interval_minutes=10080)
    first_season, last_season = 2000, 2025

    def file_list(self) -> dict[str, str]:
        base = "https://raw.githubusercontent.com/chadwickbureau/retrosheet/master/seasons"
        return {f"GL{y}.TXT": f"{base}/{y}/{'gl' if y == 2024 else 'GL'}{y}.{'txt' if y == 2024 else 'TXT'}"
                for y in range(self.first_season, self.last_season + 1)}

    def events(self) -> list[dict]:
        out = []
        for name in sorted(self.manifest()):
            for r in csv.reader(io.StringIO(self.read(name).decode("latin-1"))):
                d = r[0]
                out.append({"sport": "baseball", "competition": "MLB", "season": d[:4], "stage": "REG",
                            "event_date": date(int(d[:4]), int(d[4:6]), int(d[6:8])), "start_local": None, "start_tz": None,
                            "name": None, "home": r[6], "away": r[3], "home_score": _f(r[10]), "away_score": _f(r[9]),
                            "status": "completed", "neutral": False, "source_key": f"{d}-{r[1]}-{r[6]}",
                            "detail": {"park": r[16], "attendance": _f(r[17]), "outs": _f(r[11]), "day_night": r[12],
                                       "completion": r[13] or None}})
        return out


# ------------------------------------------------------------------------------ NBA (538)
class FiveThirtyEightNBA(GitHubFileSource):
    meta = SourceMeta(id="fivethirtyeight_nba", name="FiveThirtyEight NBA Elo (fivethirtyeight/data)", kind="dataset",
                      licence="CC BY 4.0 (FiveThirtyEight)", terms_status="approved",
                      url="https://github.com/fivethirtyeight/data/tree/master/nba-elo", live_capable=False,
                      notes="NBA/BAA/ABA games 1946-2015 with 538 pre-game Elo forecasts. Frozen dataset; no current seasons.",
                      latency="historical", min_interval_minutes=43200)
    files = {"nbaallelo.csv": "https://raw.githubusercontent.com/fivethirtyeight/data/master/nba-elo/nbaallelo.csv"}

    def events(self) -> list[dict]:
        out = []
        for r in csv.DictReader(io.StringIO(self.read("nbaallelo.csv").decode("utf-8"))):
            if r["_iscopy"] != "0":
                continue
            home_side = r["game_location"] != "A"  # row team is home (H) or listed first at a neutral site (N)
            team, opp = (r["team_id"], r["opp_id"])
            pts, opp_pts = _f(r["pts"]), _f(r["opp_pts"])
            p_team = _f(r["forecast"])
            h, a, hs, as_, ph = (team, opp, pts, opp_pts, p_team) if home_side else (opp, team, opp_pts, pts, 1 - p_team)
            m, d_, y = r["date_game"].split("/")
            out.append({"sport": "basketball", "competition": r["lg_id"], "season": r["year_id"],
                        "stage": "POST" if r["is_playoffs"] == "1" else "REG", "event_date": date(int(y), int(m), int(d_)),
                        "start_local": None, "start_tz": None, "name": None, "home": h, "away": a, "home_score": hs,
                        "away_score": as_, "status": "completed", "neutral": r["game_location"] == "N",
                        "source_key": r["game_id"], "detail": {"notes": r["notes"] or None},
                        "forecast": {"model": "fivethirtyeight_elo", "prob_home": ph,
                                     "detail": {"elo_home_pre": _f(r["elo_i"] if home_side else r["opp_elo_i"]),
                                                "elo_away_pre": _f(r["opp_elo_i"] if home_side else r["elo_i"])}}})
        return out


# ------------------------------------------------------------------------------ international football
class InternationalResults(GitHubFileSource):
    meta = SourceMeta(id="intl_results", name="International football results (martj42)", kind="community_dataset",
                      licence="CC0 1.0", terms_status="approved", url="https://github.com/martj42/international_results",
                      live_capable=False, notes="Men's full internationals 1872-present, community maintained. Includes some scheduled fixtures.",
                      latency="delayed", min_interval_minutes=1440)
    files = {"results.csv": "https://raw.githubusercontent.com/martj42/international_results/master/results.csv"}

    def events(self) -> list[dict]:
        out = []
        for r in csv.DictReader(io.StringIO(self.read("results.csv").decode("utf-8"))):
            hs, as_ = _f(r["home_score"]), _f(r["away_score"])
            d = date.fromisoformat(r["date"])
            out.append({"sport": "football", "competition": r["tournament"], "season": r["date"][:4], "stage": None,
                        "event_date": d, "start_local": None, "start_tz": None, "name": None, "home": r["home_team"],
                        "away": r["away_team"], "home_score": hs, "away_score": as_,
                        "status": "completed" if hs is not None else "scheduled", "neutral": r["neutral"] == "TRUE",
                        "source_key": f"{r['date']}|{r['home_team']}|{r['away_team']}",
                        "detail": {"city": r["city"], "country": r["country"]}})
        return out


ALL_MULTISPORT = [NFLverseSchedules, F1DB, RetrosheetGameLogs, FiveThirtyEightNBA, InternationalResults]
