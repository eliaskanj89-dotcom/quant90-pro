"""QUANT90 MCP server (stdio). Read-only research tools over the local database.

Every tool returns an envelope: data, sources, validation and errors. Claude must quote these
outputs rather than invent statistics. There are no tools that place bets or touch money.

Register with Claude Code:
    claude mcp add quant90 -- quant90 mcp
"""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from quant90.mcp_server import tools as T
from quant90.storage.db import get_engine, init_db, session_factory

INSTRUCTIONS = (
    "QUANT90 research database (multi-sport historical and scheduled data; research and paper-testing only). "
    "Answer using tool outputs only. Quote the source and freshness that each envelope reports. "
    "If a tool returns an error or 'missing', say so; do not estimate the missing value. "
    "No live data is connected; scheduled events are refreshed files, not live. Betting splits are missing everywhere. "
    "Model probabilities are estimates and were less accurate than the Pinnacle closing line in backtests."
)

server = MCPServer(name="quant90", instructions=INSTRUCTIONS, version="0.1.0")
_Session = None


def _s():
    global _Session
    if _Session is None:
        engine = get_engine()
        init_db(engine)
        _Session = session_factory(engine)
    return _Session()


def _call(fn, *args, **kwargs) -> dict:
    with _s() as s:
        return fn(s, *args, **kwargs)


@server.tool()
def search_teams(query: str) -> dict:
    """Find teams by name (aliases such as 'Manchester City' -> 'Man City' are applied)."""
    return _call(T.search_teams, query)


@server.tool()
def get_fixtures(competition: str | None = None, season: str | None = None, team: str | None = None,
                 date_from: str | None = None, date_to: str | None = None, limit: int = 50) -> dict:
    """List historical fixtures. competition: E0, SP1, D1, I1, F1 or UCL. season like '2023/24'. Dates ISO."""
    return _call(T.get_fixtures, competition, season, team, date_from, date_to, limit)


@server.tool()
def get_match(fixture_id: str) -> dict:
    """One match: result, team stats, line-ups, de-vigged 1X2 prices, stored predictions, splits status."""
    return _call(T.get_match, fixture_id)


@server.tool()
def get_h2h(team_a: str, team_b: str, limit: int = 20) -> dict:
    """Head-to-head results between two teams (most recent first)."""
    return _call(T.get_h2h, team_a, team_b, limit)


@server.tool()
def get_team_stats(team: str, competition: str | None = None, season: str | None = None) -> dict:
    """Per-season record, points, goals and shot statistics for a team, plus last-10 form."""
    return _call(T.get_team_stats, team, competition, season)


@server.tool()
def get_player_lineups(fixture_id: str) -> dict:
    """Confirmed line-ups for a fixture where StatsBomb open data has them."""
    return _call(T.get_player_lineups, fixture_id)


@server.tool()
def get_market_observations(fixture_id: str, market_key: str | None = None) -> dict:
    """Stored bookmaker prices for a fixture with overround and fair (de-vigged) probabilities."""
    return _call(T.get_market_observations, fixture_id, market_key)


@server.tool()
def run_model(home: str, away: str, competition: str, as_of: str | None = None, model: str = "dixon_coles") -> dict:
    """Fit Dixon-Coles or Poisson on matches before as_of (ISO date) and return 1X2, O/U 2.5 and BTTS estimates."""
    return _call(T.run_model, home, away, competition, as_of, model)


@server.tool()
def evaluate_hypothesis(name: str) -> dict:
    """Run a predefined test: market_vs_models, favourite_longshot, home_advantage_by_season,
    nfl_elo_vs_closing_line, nba_elo_vs_538 or mlb_elo_calibration."""
    return _call(T.evaluate_hypothesis, name)


@server.tool()
def generate_report(run_id: str | None = None) -> dict:
    """Markdown report of a stored backtest run (latest if no id)."""
    return _call(T.generate_report, run_id)


@server.tool()
def get_coverage(competition: str | None = None, detail: bool = False) -> dict:
    """Data coverage per competition (or per season with detail=true), historical vs live."""
    return _call(T.get_coverage, competition, detail)


@server.tool()
def check_source_health(check_network: bool = False) -> dict:
    """Status, licence, last ingest and freshness of every data source."""
    return _call(T.check_source_health, check_network)


@server.tool()
def get_prediction_history(fixture_id: str | None = None, model_id: str | None = None, limit: int = 100) -> dict:
    """Entries from the append-only, hash-chained prediction ledger."""
    return _call(T.get_prediction_history, fixture_id, model_id, limit)


@server.tool()
def sports_overview() -> dict:
    """Which sports, competitions and date ranges are stored, per source, and what is not covered."""
    return _call(T.sports_overview)


@server.tool()
def get_sport_events(sport: str | None = None, competition: str | None = None, season: str | None = None,
                     team: str | None = None, status: str | None = None, date_from: str | None = None,
                     date_to: str | None = None, limit: int = 100) -> dict:
    """Events in any sport (american_football, baseball, basketball, motorsport, football internationals).
    status: completed or scheduled. Scheduled events come from refreshed files and are not live."""
    return _call(T.get_sport_events, sport, competition, season, team, status, date_from, date_to, limit)


@server.tool()
def get_sport_event(event_id: str) -> dict:
    """One event with lines (and de-vigged moneyline probabilities), classification and third-party forecasts."""
    return _call(T.get_sport_event, event_id)


@server.tool()
def get_provider_status() -> dict:
    """Provider freshness against expected refresh cadence, failures and open reconciliation issues."""
    return _call(T.get_provider_status)


@server.tool()
def events_on_date(day: str | None = None, sport: str | None = None) -> dict:
    """All stored events on a date (ISO, default today UTC) across sports, with status, source and retrieval time."""
    return _call(T.events_on_date, day, sport)


@server.tool()
def upcoming_fixtures(competition: str | None = None, sport: str | None = None, days: int = 14) -> dict:
    """Scheduled or postponed events in the next N days, e.g. competition='Premier League' or 'NFL'."""
    return _call(T.upcoming_fixtures, competition, sport, days)


@server.tool()
def compare_competitors(a: str, b: str, sport: str | None = None, last_n: int = 10) -> dict:
    """Head-to-head record and recent form for two teams or athletes (names as the source spells them)."""
    return _call(T.compare_competitors, a, b, sport, last_n)


@server.tool()
def sport_event_detail(event_id: str) -> dict:
    """One event with period scores, team/athlete stats, lines and the latest multi-bookmaker odds snapshot."""
    return _call(T.sport_event_detail, event_id)


@server.tool()
def run_sport_model(name: str) -> dict:
    """Walk-forward evaluation: nfl_epa, tennis_surface, nfl_elo, nba_elo or mlb_elo. Reports log loss, Brier, ECE, CIs."""
    return _call(T.run_sport_model, name)


@server.tool()
def daily_report(day: str | None = None) -> dict:
    """Daily multi-sport briefing from stored data: today's events, next 7 days, recent results, stale sources."""
    return _call(T.daily_report, day)


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
