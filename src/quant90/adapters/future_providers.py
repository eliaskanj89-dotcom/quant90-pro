"""Adapters for sources that are planned but not active.

- ClubElo: free API, but not reachable from the current build environment (network policy).
- Sportmonks, The Odds API, Sportradar Betting Insights: paid. Disabled until the owner approves
  a subscription and sets both the API key and QUANT90_ALLOW_PAID_PROVIDERS=1.

None of these have been tested against a live API. Their request builders document the intended
endpoints only; responses are not parsed yet. They exist so the rest of the system (health page,
coverage matrix, splits schema) can treat them uniformly and mark their data as missing.
"""
from __future__ import annotations

import urllib.request

from quant90.adapters.base import Adapter, Health, PaidProviderAdapter, SourceMeta


class ClubElo(Adapter):
    meta = SourceMeta(id="clubelo", name="ClubElo", kind="api", licence="Free API; attribution to clubelo.com",
                      terms_status="approved", url="http://api.clubelo.com", live_capable=False,
                      notes="Daily club Elo ratings, ingested by the scheduled collector (global_sources.ClubEloRatings). "
                            "This entry only checks reachability from the current machine.")

    def health(self) -> Health:
        try:
            urllib.request.urlopen("http://api.clubelo.com/2024-01-01", timeout=10)  # noqa: S310
            return Health(self.meta.id, "ok", detail="reachable; ingestion not implemented yet")
        except Exception as exc:
            return Health(self.meta.id, "blocked", detail=f"not reachable from this environment: {exc}")


class Sportmonks(PaidProviderAdapter):
    env_key = "SPORTMONKS_API_TOKEN"
    meta = SourceMeta(id="sportmonks", name="Sportmonks Football API v3", kind="api",
                      licence="Commercial subscription", terms_status="not_configured",
                      url="https://api.sportmonks.com/v3/football", live_capable=True,
                      notes="Planned: fixtures, live scores, lineups, injuries, odds add-on. Not subscribed.")

    def fixtures_by_date_request(self, day: str) -> str:
        self._require()
        return f"{self.meta.url}/fixtures/date/{day}?include=participants;scores;state"


class TheOddsAPI(PaidProviderAdapter):
    env_key = "THE_ODDS_API_KEY"
    meta = SourceMeta(id="the_odds_api_paid", name="The Odds API v4 (paid tiers)", kind="api",
                      licence="Commercial subscription", terms_status="not_configured",
                      url="https://api.the-odds-api.com/v4", live_capable=True,
                      notes="Paid tiers (historical snapshots, more credits). Not approved. The free tier is used by "
                            "global_sources.TheOddsAPIFree when THE_ODDS_API_KEY is set.")

    def odds_request(self, sport_key: str, regions: str = "uk,eu", markets: str = "h2h,totals,spreads") -> str:
        self._require()
        return f"{self.meta.url}/sports/{sport_key}/odds?regions={regions}&markets={markets}&oddsFormat=decimal"


class SportradarSplits(PaidProviderAdapter):
    env_key = "SPORTRADAR_API_KEY"
    meta = SourceMeta(id="sportradar_splits", name="Sportradar Betting Insights (splits)", kind="api",
                      licence="Enterprise contract", terms_status="not_configured",
                      url="https://developer.sportradar.com/insights", live_capable=True,
                      notes="Only licensed football betting-splits source found. Pricing must be requested before any recommendation. "
                            "Until configured, every splits value in QUANT90 is explicitly 'missing'.")


ALL_FUTURE = [ClubElo(), Sportmonks(), TheOddsAPI(), SportradarSplits()]
