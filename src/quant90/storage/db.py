"""Database schema (SQLAlchemy 2). SQLite by default; PostgreSQL via QUANT90_DB_URL.

Design rules:
- Stable internal string ids; provider ids live only in provider_id_map.
- Market and split observations are append-only facts with source and timestamps.
- `prediction` is a hash-chained, append-only ledger (UPDATE/DELETE blocked by triggers).
- Missing data is explicit: e.g. splits_coverage rows with status 'missing'.
"""
from __future__ import annotations

import os
import uuid
from datetime import date, datetime

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint, create_engine, event, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def new_id() -> str:
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    pass


class Source(Base):
    __tablename__ = "source"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # e.g. 'football_data_uk'
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(40))  # dataset | api | community_dataset
    licence: Mapped[str] = mapped_column(Text)
    terms_status: Mapped[str] = mapped_column(String(40))  # approved | restricted | not_configured
    url: Mapped[str | None] = mapped_column(Text)
    live_capable: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)


class Competition(Base):
    __tablename__ = "competition"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)  # E0, SP1, D1, I1, F1, UCL
    name: Mapped[str] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(20))  # league | cup


class Season(Base):
    __tablename__ = "season"
    __table_args__ = (UniqueConstraint("competition_id", "label"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    competition_id: Mapped[str] = mapped_column(ForeignKey("competition.id"))
    label: Mapped[str] = mapped_column(String(9))  # '2023/24'


class Team(Base):
    __tablename__ = "team"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120))
    country: Mapped[str | None] = mapped_column(String(60))


class ProviderIdMap(Base):
    __tablename__ = "provider_id_map"
    __table_args__ = (UniqueConstraint("entity_type", "provider", "provider_key"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    entity_type: Mapped[str] = mapped_column(String(20))  # team | player | competition
    internal_id: Mapped[str] = mapped_column(String(32), index=True)
    provider: Mapped[str] = mapped_column(String(64))
    provider_key: Mapped[str] = mapped_column(String(200))
    method: Mapped[str] = mapped_column(String(40))  # exact | alias_table | manual
    confidence: Mapped[float] = mapped_column(Float, default=1.0)


class Fixture(Base):
    __tablename__ = "fixture"
    __table_args__ = (UniqueConstraint("competition_id", "match_date", "home_team_id", "away_team_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    competition_id: Mapped[str] = mapped_column(ForeignKey("competition.id"), index=True)
    season_id: Mapped[str] = mapped_column(ForeignKey("season.id"), index=True)
    match_date: Mapped[date] = mapped_column(Date, index=True)
    kickoff_local: Mapped[str | None] = mapped_column(String(5))  # HH:MM as published, timezone unspecified
    stage: Mapped[str | None] = mapped_column(String(60))
    home_team_id: Mapped[str] = mapped_column(ForeignKey("team.id"), index=True)
    away_team_id: Mapped[str] = mapped_column(ForeignKey("team.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="completed")
    fthg: Mapped[int | None] = mapped_column(Integer)
    ftag: Mapped[int | None] = mapped_column(Integer)
    hthg: Mapped[int | None] = mapped_column(Integer)
    htag: Mapped[int | None] = mapped_column(Integer)
    referee: Mapped[str | None] = mapped_column(String(120))
    neutral: Mapped[bool] = mapped_column(Boolean, default=False)
    result_note: Mapped[str | None] = mapped_column(String(80))  # e.g. 'a.e.t. 4-2; pens 3-2' (FT fields hold the 90-minute score)
    result_source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class TeamMatchStats(Base):
    __tablename__ = "team_match_stats"
    __table_args__ = (UniqueConstraint("fixture_id", "side", "source_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    fixture_id: Mapped[str] = mapped_column(ForeignKey("fixture.id"), index=True)
    team_id: Mapped[str] = mapped_column(ForeignKey("team.id"))
    side: Mapped[str] = mapped_column(String(4))  # home | away
    shots: Mapped[int | None] = mapped_column(Integer)
    shots_on_target: Mapped[int | None] = mapped_column(Integer)
    corners: Mapped[int | None] = mapped_column(Integer)
    fouls: Mapped[int | None] = mapped_column(Integer)
    yellow: Mapped[int | None] = mapped_column(Integer)
    red: Mapped[int | None] = mapped_column(Integer)
    xg: Mapped[float | None] = mapped_column(Float)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))


class Player(Base):
    __tablename__ = "player"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(160))
    country: Mapped[str | None] = mapped_column(String(60))


class Lineup(Base):
    __tablename__ = "lineup"
    __table_args__ = (UniqueConstraint("fixture_id", "player_id", "source_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    fixture_id: Mapped[str] = mapped_column(ForeignKey("fixture.id"), index=True)
    team_id: Mapped[str] = mapped_column(ForeignKey("team.id"))
    player_id: Mapped[str] = mapped_column(ForeignKey("player.id"))
    position: Mapped[str | None] = mapped_column(String(60))
    starter: Mapped[bool] = mapped_column(Boolean)
    lineup_status: Mapped[str] = mapped_column(String(12))  # confirmed | predicted
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))


class PlayerMatchStats(Base):
    __tablename__ = "player_match_stats"
    __table_args__ = (UniqueConstraint("fixture_id", "player_id", "source_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    fixture_id: Mapped[str] = mapped_column(ForeignKey("fixture.id"), index=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("player.id"), index=True)
    team_id: Mapped[str] = mapped_column(ForeignKey("team.id"))
    shots: Mapped[int | None] = mapped_column(Integer)
    goals: Mapped[int | None] = mapped_column(Integer)
    xg: Mapped[float | None] = mapped_column(Float)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))


class Bookmaker(Base):
    __tablename__ = "bookmaker"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # e.g. 'pinnacle'
    name: Mapped[str] = mapped_column(String(120))


class PriceObservation(Base):
    __tablename__ = "price_observation"
    __table_args__ = (UniqueConstraint("fixture_id", "bookmaker_id", "market_key", "selection", "phase", "source_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    fixture_id: Mapped[str] = mapped_column(ForeignKey("fixture.id"), index=True)
    bookmaker_id: Mapped[str] = mapped_column(ForeignKey("bookmaker.id"))
    market_key: Mapped[str] = mapped_column(String(40))  # canonical, e.g. FT:1X2, FT:TOTAL:2.5, FT:AH:-0.5
    selection: Mapped[str] = mapped_column(String(20))  # H/D/A, over/under, home/away
    line: Mapped[float | None] = mapped_column(Float)
    odds_decimal: Mapped[float] = mapped_column(Float)
    odds_raw: Mapped[str] = mapped_column(String(20))
    odds_format: Mapped[str] = mapped_column(String(12), default="decimal")
    phase: Mapped[str] = mapped_column(String(20))  # opening_snapshot | closing | intermediate
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # None when the source gives no time
    capture_note: Mapped[str | None] = mapped_column(Text)
    in_play: Mapped[bool] = mapped_column(Boolean, default=False)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))


class SplitObservation(Base):
    """Betting splits. Only genuine, licensed observations may be stored here."""
    __tablename__ = "split_observation"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    fixture_id: Mapped[str] = mapped_column(ForeignKey("fixture.id"), index=True)
    provider: Mapped[str] = mapped_column(String(64))
    originating_bookmakers: Mapped[str | None] = mapped_column(Text)
    market_key: Mapped[str] = mapped_column(String(40))
    selection: Mapped[str] = mapped_column(String(20))
    line: Mapped[float | None] = mapped_column(Float)
    ticket_pct: Mapped[float | None] = mapped_column(Float)
    money_pct: Mapped[float | None] = mapped_column(Float)
    sample_note: Mapped[str | None] = mapped_column(Text)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))


class SplitsCoverage(Base):
    __tablename__ = "splits_coverage"
    __table_args__ = (UniqueConstraint("provider", "competition_id", "season_label"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    provider: Mapped[str] = mapped_column(String(64))
    competition_id: Mapped[str] = mapped_column(ForeignKey("competition.id"))
    season_label: Mapped[str] = mapped_column(String(9))
    status: Mapped[str] = mapped_column(String(12))  # missing | partial | available
    note: Mapped[str] = mapped_column(Text)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TeamRating(Base):
    __tablename__ = "team_rating"
    __table_args__ = (UniqueConstraint("team_id", "model", "as_of"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    team_id: Mapped[str] = mapped_column(ForeignKey("team.id"), index=True)
    model: Mapped[str] = mapped_column(String(40))
    as_of: Mapped[date] = mapped_column(Date)
    rating: Mapped[float] = mapped_column(Float)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))


class Prediction(Base):
    """Append-only, hash-chained prediction ledger."""
    __tablename__ = "prediction"
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fixture_id: Mapped[str] = mapped_column(ForeignKey("fixture.id"), index=True)
    run_id: Mapped[str] = mapped_column(String(32), index=True)
    model_id: Mapped[str] = mapped_column(String(60))
    model_version: Mapped[str] = mapped_column(String(40))
    family: Mapped[str] = mapped_column(String(20))  # independent | market | market_informed
    market_key: Mapped[str] = mapped_column(String(40))
    selection: Mapped[str] = mapped_column(String(20))
    probability: Mapped[float] = mapped_column(Float)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    mode: Mapped[str] = mapped_column(String(30))  # backtest_replay | paper_live
    prev_hash: Mapped[str] = mapped_column(String(64))
    record_hash: Mapped[str] = mapped_column(String(64), unique=True)


class BacktestRun(Base):
    __tablename__ = "backtest_run"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    config: Mapped[dict] = mapped_column(JSON)
    summary: Mapped[dict] = mapped_column(JSON)
    code_version: Mapped[str | None] = mapped_column(String(64))


class IngestRun(Base):
    __tablename__ = "ingest_run"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20))  # ok | partial | failed | blocked
    rows_in: Mapped[int] = mapped_column(Integer, default=0)
    rows_written: Mapped[int] = mapped_column(Integer, default=0)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


# ------------------------------------------------------------------ multi-sport layer
class SportEvent(Base):
    """One game, race or bout in any sport. Football keeps its richer tables above; this layer
    holds every other sport (and football sources outside the club-league model, e.g. internationals)."""
    __tablename__ = "sport_event"
    __table_args__ = (UniqueConstraint("source_id", "source_key"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    sport: Mapped[str] = mapped_column(String(30), index=True)  # american_football | baseball | basketball | motorsport | football
    competition: Mapped[str] = mapped_column(String(80), index=True)  # NFL, MLB, NBA, F1, FIFA World Cup, ...
    season: Mapped[str] = mapped_column(String(12), index=True)
    stage: Mapped[str | None] = mapped_column(String(60))  # REG, POST, round name, ...
    event_date: Mapped[date] = mapped_column(Date, index=True)
    start_local: Mapped[str | None] = mapped_column(String(25))  # as published; zone in start_tz
    start_tz: Mapped[str | None] = mapped_column(String(40))
    name: Mapped[str | None] = mapped_column(String(160))  # e.g. 'Monaco Grand Prix'
    home: Mapped[str | None] = mapped_column(String(120), index=True)
    away: Mapped[str | None] = mapped_column(String(120), index=True)
    home_score: Mapped[float | None] = mapped_column(Float)
    away_score: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20))  # scheduled | completed | postponed | cancelled
    neutral: Mapped[bool] = mapped_column(Boolean, default=False)
    detail: Mapped[dict | None] = mapped_column(JSON)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))
    source_key: Mapped[str] = mapped_column(String(120))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SportEventResult(Base):
    """Per-competitor result for multi-competitor events (e.g. F1 race classification)."""
    __tablename__ = "sport_event_result"
    __table_args__ = (UniqueConstraint("event_id", "competitor", "source_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(ForeignKey("sport_event.id"), index=True)
    competitor: Mapped[str] = mapped_column(String(120))
    team: Mapped[str | None] = mapped_column(String(120))
    position: Mapped[int | None] = mapped_column(Integer)
    position_text: Mapped[str | None] = mapped_column(String(10))
    grid: Mapped[int | None] = mapped_column(Integer)
    points: Mapped[float | None] = mapped_column(Float)
    status_text: Mapped[str | None] = mapped_column(String(60))
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))


class SportEventLine(Base):
    """Betting lines for multi-sport events, only as published by a licensed/free source."""
    __tablename__ = "sport_event_line"
    __table_args__ = (UniqueConstraint("event_id", "market", "selection", "phase", "source_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(ForeignKey("sport_event.id"), index=True)
    market: Mapped[str] = mapped_column(String(20))  # moneyline | spread | total
    selection: Mapped[str] = mapped_column(String(10))  # home | away | over | under
    line: Mapped[float | None] = mapped_column(Float)
    odds_american: Mapped[float | None] = mapped_column(Float)
    odds_decimal: Mapped[float | None] = mapped_column(Float)
    phase: Mapped[str] = mapped_column(String(20))
    capture_note: Mapped[str | None] = mapped_column(Text)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))


class SportEventForecast(Base):
    """Published third-party forecasts (e.g. FiveThirtyEight Elo), kept separate from our ledger."""
    __tablename__ = "sport_event_forecast"
    __table_args__ = (UniqueConstraint("event_id", "model", "source_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(ForeignKey("sport_event.id"), index=True)
    model: Mapped[str] = mapped_column(String(60))
    prob_home: Mapped[float] = mapped_column(Float)
    detail: Mapped[dict | None] = mapped_column(JSON)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))


class SportEventPeriod(Base):
    """Score by period (half, quarter, set, inning, innings) as published by the source."""
    __tablename__ = "sport_event_period"
    __table_args__ = (UniqueConstraint("event_id", "period", "source_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(ForeignKey("sport_event.id"), index=True)
    period: Mapped[str] = mapped_column(String(20))  # 'HT', 'Q1', 'S1', 'I1', 'inn1' ...
    seq: Mapped[int] = mapped_column(Integer)
    home: Mapped[float | None] = mapped_column(Float)
    away: Mapped[float | None] = mapped_column(Float)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))


class SportEventStat(Base):
    """A team or athlete statistic for one event (long format: one row per entity and stat)."""
    __tablename__ = "sport_event_stat"
    __table_args__ = (UniqueConstraint("event_id", "entity_kind", "entity", "stat", "source_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(ForeignKey("sport_event.id"), index=True)
    entity_kind: Mapped[str] = mapped_column(String(10))  # team | athlete
    entity: Mapped[str] = mapped_column(String(120), index=True)
    side: Mapped[str | None] = mapped_column(String(10))  # home | away | None (multi-participant)
    stat: Mapped[str] = mapped_column(String(60), index=True)
    value: Mapped[float | None] = mapped_column(Float)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))


class Athlete(Base):
    """An individual competitor (tennis player, driver, fighter, chess player) as named by a source."""
    __tablename__ = "athlete"
    __table_args__ = (UniqueConstraint("sport", "source_id", "source_key"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    sport: Mapped[str] = mapped_column(String(30), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    country: Mapped[str | None] = mapped_column(String(60))
    detail: Mapped[dict | None] = mapped_column(JSON)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))
    source_key: Mapped[str] = mapped_column(String(120))


class SportEventPrice(Base):
    """Append-only multi-bookmaker price snapshot (e.g. The Odds API). Each poll adds rows; movement =
    the sequence of captured_at values. Never overwritten."""
    __tablename__ = "sport_event_price"
    __table_args__ = (UniqueConstraint("event_id", "bookmaker", "market", "selection", "line", "captured_at", "source_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(ForeignKey("sport_event.id"), index=True)
    bookmaker: Mapped[str] = mapped_column(String(60))
    market: Mapped[str] = mapped_column(String(20))  # h2h | spreads | totals
    selection: Mapped[str] = mapped_column(String(120))
    line: Mapped[float | None] = mapped_column(Float)
    odds_decimal: Mapped[float] = mapped_column(Float)
    bookmaker_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))


class ReconciliationLog(Base):
    """Every change to a stored result or status, and every cross-source disagreement."""
    __tablename__ = "reconciliation_log"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # result_changed | status_changed | cross_source_mismatch
    entity: Mapped[str] = mapped_column(String(30))  # fixture | sport_event
    entity_id: Mapped[str] = mapped_column(String(32), index=True)
    detail: Mapped[dict] = mapped_column(JSON)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)


LEDGER_TRIGGERS_SQLITE = [
    "CREATE TRIGGER IF NOT EXISTS prediction_no_update BEFORE UPDATE ON prediction "
    "BEGIN SELECT RAISE(ABORT, 'prediction ledger is append-only'); END;",
    "CREATE TRIGGER IF NOT EXISTS prediction_no_delete BEFORE DELETE ON prediction "
    "BEGIN SELECT RAISE(ABORT, 'prediction ledger is append-only'); END;",
]
LEDGER_TRIGGERS_POSTGRES = [
    "CREATE OR REPLACE FUNCTION prediction_append_only() RETURNS trigger AS $$ "
    "BEGIN RAISE EXCEPTION 'prediction ledger is append-only'; END; $$ LANGUAGE plpgsql;",
    "DROP TRIGGER IF EXISTS prediction_append_only ON prediction;",
    "CREATE TRIGGER prediction_append_only BEFORE UPDATE OR DELETE ON prediction "
    "FOR EACH ROW EXECUTE FUNCTION prediction_append_only();",
]


def db_url() -> str:
    return os.environ.get("QUANT90_DB_URL", "sqlite:///data/quant90.sqlite")


def get_engine(url: str | None = None):
    url = url or db_url()
    if url.startswith("sqlite:///"):
        path = url.removeprefix("sqlite:///")
        if path and path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    engine = create_engine(url, future=True)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def _fk(dbapi_conn, _):  # noqa: ANN001
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()
    return engine


def append_only_triggers(dialect: str, tables) -> list[str]:
    out = []
    for t in tables:
        if dialect == "sqlite":
            for op in ("UPDATE", "DELETE"):
                out.append(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t} "
                           f"BEGIN SELECT RAISE(ABORT, '{t} is append-only'); END;")
        else:
            out += [f"CREATE OR REPLACE FUNCTION {t}_append_only() RETURNS trigger AS $$ "
                    f"BEGIN RAISE EXCEPTION '{t} is append-only'; END; $$ LANGUAGE plpgsql;",
                    f"DROP TRIGGER IF EXISTS {t}_append_only ON {t};",
                    f"CREATE TRIGGER {t}_append_only BEFORE UPDATE OR DELETE ON {t} "
                    f"FOR EACH ROW EXECUTE FUNCTION {t}_append_only();"]
    return out


# Columns added after the first release. create_all never alters an existing table, so add them here (idempotent).
ADDED_COLUMNS = [("research_entry", "units", "FLOAT DEFAULT 1.0"), ("research_entry", "model_version", "VARCHAR(40)")]
EXTRA_INDEXES = ["CREATE UNIQUE INDEX IF NOT EXISTS uq_auto_settlement ON pick_settlement (pick_id) WHERE settled_by = 'auto'"]


def _add_missing_columns(engine) -> None:
    from sqlalchemy import inspect
    insp = inspect(engine)
    for table, col, ddl in ADDED_COLUMNS:
        if insp.has_table(table) and col not in {c["name"] for c in insp.get_columns(table)}:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))


def init_db(engine) -> None:
    from quant90.storage import commercial  # noqa: F401  registers the membership tables on Base
    Base.metadata.create_all(engine)
    _add_missing_columns(engine)
    triggers = (LEDGER_TRIGGERS_SQLITE if engine.dialect.name == "sqlite" else LEDGER_TRIGGERS_POSTGRES) \
        + append_only_triggers(engine.dialect.name, commercial.APPEND_ONLY)
    with engine.begin() as conn:
        for stmt in triggers + EXTRA_INDEXES:
            conn.execute(text(stmt))


def session_factory(engine):
    return sessionmaker(engine, expire_on_commit=False, future=True)
