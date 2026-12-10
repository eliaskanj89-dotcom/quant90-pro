"""Historical ingestion: Football-Data.co.uk, openfootball UCL, StatsBomb open data.

Idempotent: existing fixtures (competition, date, home, away) are skipped. Every run is logged in
ingest_run with row counts and errors. Nothing is fabricated: incomplete price sets are skipped,
missing statistics stay NULL, and betting splits are recorded as 'missing' coverage.
"""
from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from quant90.adapters.football_data_uk import DIVISIONS, FootballDataUK, season_label
from quant90.adapters.future_providers import ALL_FUTURE
from quant90.adapters.openfootball_ucl import OpenFootballUCL
from quant90.adapters.statsbomb import StatsBombOpenData, shot_summary
from quant90.core.provenance import utcnow
from quant90.identity.resolve import Resolver
from quant90.storage.db import (Bookmaker, Competition, Fixture, IngestRun, Lineup, Player, PlayerMatchStats, PriceObservation,
                                ProviderIdMap, ReconciliationLog, Season, Source, SplitsCoverage, TeamMatchStats)

COMPETITIONS = {**{k: (v[0], v[1], "league") for k, v in DIVISIONS.items()}, "UCL": ("UEFA Champions League", "Europe", "cup")}
COVERED_COUNTRIES = {"ENG", "ESP", "GER", "ITA", "FRA"}
BOOKMAKERS = {"pinnacle": "Pinnacle", "bet365": "Bet365", "market_avg": "Market average (Football-Data.co.uk)",
              "market_max": "Market maximum (Football-Data.co.uk)", "william_hill": "William Hill", "bwin": "Bwin"}


def data_dir() -> Path:
    return Path(os.environ.get("QUANT90_DATA_DIR", "data"))


def _int(v):
    try:
        return None if pd.isna(v) else int(v)
    except (TypeError, ValueError):
        return None


class Ingestor:
    def __init__(self, session: Session, root: Path | None = None):
        self.s = session
        self.root = root or data_dir()
        self.resolver: Resolver | None = None
        self._seasons: dict[tuple[str, str], str] = {}
        self._fixture_keys: dict[tuple, str] = {}

    # ------------------------------------------------------------ reference data
    def seed(self) -> None:
        adapters = [FootballDataUK(self.root), OpenFootballUCL(self.root), StatsBombOpenData(self.root), *ALL_FUTURE]
        for a in adapters:
            m = a.meta
            if self.s.get(Source, m.id) is None:
                self.s.add(Source(id=m.id, name=m.name, kind=m.kind, licence=m.licence, terms_status=m.terms_status,
                                  url=m.url, live_capable=m.live_capable, notes=m.notes))
        for code, (name, country, kind) in COMPETITIONS.items():
            if self.s.get(Competition, code) is None:
                self.s.add(Competition(id=code, code=code, name=name, country=country, kind=kind))
        for bid, name in BOOKMAKERS.items():
            if self.s.get(Bookmaker, bid) is None:
                self.s.add(Bookmaker(id=bid, name=name))
        self.s.flush()
        self.resolver = Resolver(self.s)
        for sn in self.s.execute(select(Season)).scalars():
            self._seasons[(sn.competition_id, sn.label)] = sn.id
        for f in self.s.execute(select(Fixture.id, Fixture.competition_id, Fixture.match_date,
                                       Fixture.home_team_id, Fixture.away_team_id)):
            self._fixture_keys[(f.competition_id, f.match_date, f.home_team_id, f.away_team_id)] = f.id

    def season(self, comp: str, label: str) -> str:
        key = (comp, label)
        if key not in self._seasons:
            sn = Season(competition_id=comp, label=label)
            self.s.add(sn)
            self.s.flush()
            self._seasons[key] = sn.id
        return self._seasons[key]

    def _run(self, source_id: str) -> IngestRun:
        run = IngestRun(source_id=source_id, started_at=utcnow(), status="running", detail={})
        self.s.add(run)
        self.s.flush()
        return run

    # ------------------------------------------------------------ Football-Data.co.uk
    def football_data(self) -> IngestRun:
        run = self._run("football_data_uk")
        fd = FootballDataUK(self.root / "raw" / "football_data_uk")
        files = fd.files()
        rows_in = written = prices = 0
        errors = []
        for div, code, path, sha in files:
            try:
                df = fd.read(path, sha)
            except Exception as exc:  # checksum or parse failure: record and skip the file
                errors.append(f"{path.name}: {exc}")
                continue
            sid = self.season(div, season_label(code))
            price_batch, stat_batch = [], []
            for _, r in df.iterrows():
                rows_in += 1
                h = self.resolver.team("football_data_uk", str(r.HomeTeam))
                a = self.resolver.team("football_data_uk", str(r.AwayTeam))
                key = (div, r.match_date, h, a)
                if key in self._fixture_keys:
                    continue
                fx = Fixture(competition_id=div, season_id=sid, match_date=r.match_date,
                             kickoff_local=str(r.Time) if "Time" in r and pd.notna(r.get("Time")) else None,
                             home_team_id=h, away_team_id=a, status="completed",
                             fthg=_int(r.FTHG), ftag=_int(r.FTAG), hthg=_int(r.get("HTHG")), htag=_int(r.get("HTAG")),
                             referee=r.get("Referee") if pd.notna(r.get("Referee")) else None,
                             result_source_id="football_data_uk")
                self.s.add(fx)
                self.s.flush()
                self._fixture_keys[key] = fx.id
                written += 1
                for side, team, cols in [("home", h, ("HS", "HST", "HC", "HF", "HY", "HR")),
                                         ("away", a, ("AS", "AST", "AC", "AF", "AY", "AR"))]:
                    vals = [_int(r.get(c)) for c in cols]
                    if any(v is not None for v in vals):
                        stat_batch.append(dict(fixture_id=fx.id, team_id=team, side=side, shots=vals[0],
                                               shots_on_target=vals[1], corners=vals[2], fouls=vals[3], yellow=vals[4],
                                               red=vals[5], xg=None, source_id="football_data_uk"))
                for p in fd.price_rows(r):
                    p.pop("column")
                    price_batch.append(dict(fixture_id=fx.id, odds_format="decimal", captured_at=None, in_play=False,
                                            source_id="football_data_uk", **p))
            if stat_batch:
                self.s.execute(insert(TeamMatchStats), stat_batch)
            if price_batch:
                self.s.execute(insert(PriceObservation), price_batch)
                prices += len(price_batch)
        run.status = "ok" if not errors else ("partial" if written else "failed")
        run.rows_in, run.rows_written, run.finished_at = rows_in, written, utcnow()
        run.detail = {"files": len(files), "price_rows": prices, "errors": errors}
        return run

    # ------------------------------------------------------------ openfootball UCL
    def ucl(self) -> IngestRun:
        run = self._run("openfootball_ucl")
        of = OpenFootballUCL(self.root / "raw" / "openfootball" / "champions-league")
        rows_in = written = 0
        for season_dir in of.seasons():
            label = f"{season_dir[:4]}/{season_dir[-2:]}"
            sid = self.season("UCL", label)
            for m in of.load(season_dir):
                rows_in += 1
                h = self.resolver.team("openfootball", m["home"], m["home_country"], m["home_country"] in COVERED_COUNTRIES)
                a = self.resolver.team("openfootball", m["away"], m["away_country"], m["away_country"] in COVERED_COUNTRIES)
                key = ("UCL", m["match_date"], h, a)
                if key in self._fixture_keys:
                    continue
                neutral = (m["stage"] or "").endswith("Final") and "Semi" not in m["stage"] and "Quarter" not in m["stage"]
                neutral = neutral or (season_dir == "2019-20" and m["match_date"] >= date(2020, 8, 12))
                fx = Fixture(competition_id="UCL", season_id=sid, match_date=m["match_date"], kickoff_local=m["kickoff_local"],
                             stage=m["stage"], home_team_id=h, away_team_id=a, status="completed", fthg=m["fthg"],
                             ftag=m["ftag"], hthg=m["hthg"], htag=m["htag"], neutral=neutral,
                             result_note=m["result_note"], result_source_id="openfootball_ucl")
                self.s.add(fx)
                self.s.flush()
                self._fixture_keys[key] = fx.id
                written += 1
        run.status, run.rows_in, run.rows_written, run.finished_at = "ok", rows_in, written, utcnow()
        run.detail = {"seasons": of.seasons(), "identity_unresolved": [r for r in self.resolver.report if r["provider"] == "openfootball"]}
        return run

    # ------------------------------------------------------------ StatsBomb
    def statsbomb(self) -> IngestRun:
        run = self._run("statsbomb_open")
        sb = StatsBombOpenData(self.root / "raw" / "statsbomb" / "open-data")
        rows_in = matched = created = lineup_rows = event_matches = 0
        players: dict[int, str] = {m.provider_key: m.internal_id for m in self.s.execute(
            select(ProviderIdMap).where(ProviderIdMap.entity_type == "player", ProviderIdMap.provider == "statsbomb")).scalars()}
        for m, code in sb.matches():
            rows_in += 1
            d = date.fromisoformat(m["match_date"])
            must = code in DIVISIONS or code == "UCL"
            h = self.resolver.team("statsbomb", m["home_team"]["home_team_name"], m["home_team"].get("country", {}).get("name"), must)
            a = self.resolver.team("statsbomb", m["away_team"]["away_team_name"], m["away_team"].get("country", {}).get("name"), must)
            key = (code, d, h, a)
            fid = self._fixture_keys.get(key)
            if fid is None:
                y = int(m["season"]["season_name"][:4])
                sid = self.season(code, f"{y}/{(y + 1) % 100:02d}")
                fx = Fixture(competition_id=code, season_id=sid, match_date=d, kickoff_local=(m.get("kick_off") or "")[:5] or None,
                             stage=m.get("competition_stage", {}).get("name"), home_team_id=h, away_team_id=a,
                             status="completed", fthg=m["home_score"], ftag=m["away_score"],
                             referee=(m.get("referee") or {}).get("name"), result_source_id="statsbomb_open",
                             neutral=code == "UCL")
                self.s.add(fx)
                self.s.flush()
                fid = fx.id
                self._fixture_keys[key] = fid
                created += 1
            else:
                matched += 1
                fx = self.s.get(Fixture, fid)
                if (fx.fthg, fx.ftag) != (m["home_score"], m["away_score"]) and fx.result_note is None:
                    self.s.add(ReconciliationLog(checked_at=utcnow(), kind="cross_source_mismatch", entity="fixture",
                                                 entity_id=fid, resolved=False,
                                                 detail={"stored": [fx.fthg, fx.ftag], "stored_source": fx.result_source_id,
                                                         "statsbomb": [m["home_score"], m["away_score"]],
                                                         "statsbomb_match_id": m["match_id"]}))
            lineup_rows += self._statsbomb_lineups(sb, m, fid, h, a, players)
            event_matches += self._statsbomb_events(sb, m, fid, h, a, players)
        run.status, run.rows_in, run.rows_written, run.finished_at = "ok", rows_in, created, utcnow()
        run.detail = {"matched_existing_fixtures": matched, "created_fixtures": created, "lineup_rows": lineup_rows,
                      "matches_with_events": event_matches,
                      "commit": sb.commit(), "identity_unresolved": [r for r in self.resolver.report if r["provider"] == "statsbomb"]}
        return run

    def _statsbomb_lineups(self, sb, m: dict, fid: str, h: str, a: str, players: dict) -> int:
        lu = sb.lineups(m["match_id"])
        if not lu:
            return 0
        exists = self.s.execute(select(Lineup.id).where(Lineup.fixture_id == fid, Lineup.source_id == "statsbomb_open").limit(1)).first()
        if exists:
            return 0
        batch = []
        for team in lu:
            tid = h if team["team_name"] == m["home_team"]["home_team_name"] else a
            for p in team["lineup"]:
                pid = self._player(players, p["player_id"], p.get("player_nickname") or p["player_name"],
                                   (p.get("country") or {}).get("name"))
                positions = p.get("positions") or []
                if not positions:
                    continue  # unused substitute
                starter = any(x.get("start_reason") == "Starting XI" for x in positions)
                batch.append(dict(fixture_id=fid, team_id=tid, player_id=pid, position=positions[0].get("position"),
                                  starter=starter, lineup_status="confirmed", source_id="statsbomb_open"))
        if batch:
            self.s.execute(insert(Lineup), batch)
        return len(batch)

    def _player(self, players: dict, sb_id, name, country=None) -> str:
        key = str(sb_id)
        if key not in players:
            pl = Player(name=name, country=country)
            self.s.add(pl)
            self.s.flush()
            self.s.add(ProviderIdMap(entity_type="player", internal_id=pl.id, provider="statsbomb", provider_key=key,
                                     method="provider_id", confidence=1.0))
            players[key] = pl.id
        return players[key]

    def _statsbomb_events(self, sb, m: dict, fid: str, h: str, a: str, players: dict) -> int:
        """Shot summaries from event files. Idempotent per fixture."""
        done = self.s.execute(select(TeamMatchStats.id).where(TeamMatchStats.fixture_id == fid,
                                                              TeamMatchStats.source_id == "statsbomb_open").limit(1)).first()
        if done:
            return 0
        ev = sb.events(m["match_id"])
        if ev is None:
            return 0
        teams, pls = shot_summary(ev)
        home_name, away_name = m["home_team"]["home_team_name"], m["away_team"]["away_team_name"]
        for side, name, tid in (("home", home_name, h), ("away", away_name, a)):
            t = teams.get(name, {"shots": 0, "shots_on_target": 0, "xg": 0.0})
            self.s.add(TeamMatchStats(fixture_id=fid, team_id=tid, side=side, shots=t["shots"],
                                      shots_on_target=t["shots_on_target"], xg=round(t["xg"], 4), source_id="statsbomb_open"))
        for pid, d in pls.items():
            self.s.add(PlayerMatchStats(fixture_id=fid, player_id=self._player(players, pid, d["name"]),
                                        team_id=h if d["team"] == home_name else a, shots=d["shots"], goals=d["goals"],
                                        xg=round(d["xg"], 4), source_id="statsbomb_open"))
        self.s.flush()
        return 1

    # ------------------------------------------------------------ betting splits: explicit missing coverage
    def splits_missing(self) -> int:
        n = 0
        now = utcnow()
        for (comp, label) in self._seasons:
            exists = self.s.execute(select(SplitsCoverage.id).where(SplitsCoverage.provider == "sportradar_splits",
                                                                    SplitsCoverage.competition_id == comp,
                                                                    SplitsCoverage.season_label == label)).first()
            if not exists:
                self.s.add(SplitsCoverage(provider="sportradar_splits", competition_id=comp, season_label=label, status="missing",
                                          note="No licensed betting-splits provider is configured. No values exist; none are estimated.",
                                          checked_at=now))
                n += 1
        return n


def ingest_all(session: Session, root: Path | None = None) -> dict:
    ing = Ingestor(session, root)
    ing.seed()
    out = {}
    for name, fn in [("football_data_uk", ing.football_data), ("openfootball_ucl", ing.ucl), ("statsbomb_open", ing.statsbomb)]:
        run = fn()
        session.commit()
        out[name] = {"status": run.status, "rows_in": run.rows_in, "rows_written": run.rows_written, "detail": run.detail}
    out["splits_coverage_rows_marked_missing"] = ing.splits_missing()
    session.commit()
    return out
