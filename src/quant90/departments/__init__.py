"""The six logical departments of the private research system. These are software modules (and their documented
mandates), not separate running agents. `status` says what exists today; `modules` lists the code that does the work,
and a test checks that every listed module really imports, so this map cannot drift from the code."""
from __future__ import annotations

DEPARTMENTS: dict[str, dict] = {
    "Q90 Quant": {
        "mandate": "Probability estimation, model calibration, sport-specific research, benchmarking.",
        "status": "partial: football (base rate, Elo, Poisson, Dixon-Coles) and two-way Elo for NFL/NBA/MLB; no proven edge",
        "modules": ["quant90.models.baselines", "quant90.backtest.walkforward", "quant90.backtest.multisport_eval", "quant90.core.metrics"],
    },
    "Q90 Fundamentals": {
        "mandate": "Team strength, player performance, injuries, lineups, context and scheduling data.",
        "status": "planned: no licensed injury or lineup feed; only results, ratings and StatsBomb open events (research only)",
        "modules": ["quant90.adapters.statsbomb", "quant90.adapters.multisport"],
    },
    "Q90 Market": {
        "mandate": "Market efficiency, bookmaker probability comparisons, price behaviour, market data quality.",
        "status": "implemented for football history (Pinnacle close, margins, calibration); live prices need The Odds API key",
        "modules": ["quant90.core.odds", "quant90.adapters.football_data_uk", "quant90.reporting.monitor"],
    },
    "Q90 Behavioral": {
        "mandate": "Blacksmith lab, public-sentiment and bias hypotheses, independent hypothesis testing.",
        "status": "implemented: claims laboratory with preregistration; most claims not supported or untestable",
        "modules": ["quant90.adapters.splits"],
    },
    "Q90 Risk": {
        "mandate": "Uncertainty, variance, correlation, drawdown, sample-size adequacy, model limits.",
        "status": "implemented: bootstrap intervals, drawdown, 300-play and 1,000-event thresholds",
        "modules": ["quant90.core.metrics", "quant90.services.tracker"],
    },
    "Q90 Verification": {
        "mandate": "Independent validation, provenance, publication integrity, settlement checks, accounting audit.",
        "status": "implemented: hash-chained ledgers, prospective archive, settlement rules, rights gate, backups",
        "modules": ["quant90.core.ledger", "quant90.core.provenance", "quant90.services.prospective", "quant90.services.publishing",
                    "quant90.services.rights", "quant90.storage.backup", "quant90.core.settlement"],
    },
}

# Sport coverage. "implemented" means data is stored today; "planned" means no reliable licensed source is wired yet.
COVERAGE: list[dict] = [
    {"sport": "Football", "status": "implemented", "competitions": "Top-5 leagues 1993/94 to date (Football-Data), UCL (openfootball), internationals",
     "variables": "results, 1X2 odds incl. Pinnacle close, Elo", "forecast": "yes (Elo, Poisson, Dixon-Coles; market wins)",
     "settle": "yes (moneyline, totals, spreads)", "rights": "mixed: openfootball CC0 ok; Football-Data and ClubElo pending", "limits": "no lineups or injuries; Pinnacle close ends ~Jan 2026"},
    {"sport": "American football", "status": "implemented", "competitions": "NFL (nflverse)", "variables": "scores, schedules, lines",
     "forecast": "two-way Elo (market wins)", "settle": "yes", "rights": "CC BY with attribution; upstream line origin unverified", "limits": "no injuries"},
    {"sport": "Basketball", "status": "partial", "competitions": "NBA Elo history to 2015 only", "variables": "scores", "forecast": "two-way Elo (stale)",
     "settle": "no live results source", "rights": "CC BY (frozen data)", "limits": "not a current source"},
    {"sport": "Baseball", "status": "partial", "competitions": "MLB game logs (Retrosheet)", "variables": "scores", "forecast": "two-way Elo",
     "settle": "historical only", "rights": "notice required", "limits": "no live results feed"},
    {"sport": "Formula 1", "status": "partial", "competitions": "F1DB, Jolpica, OpenF1", "variables": "results, standings", "forecast": "none",
     "settle": "none (no supported market)", "rights": "F1DB CC BY; Jolpica/OpenF1 terms unreviewed", "limits": "no forecasting"},
    {"sport": "Tennis", "status": "planned", "competitions": "none usable commercially", "variables": "-", "forecast": "none",
     "settle": "none", "rights": "Sackmann/MCP are non-commercial", "limits": "no commercial source found"},
    {"sport": "Ice hockey, MMA, boxing, cricket, rugby, golf, volleyball, handball, esports", "status": "planned",
     "competitions": "Cricsheet (cricket, ODbL) host blocked here; others none", "variables": "-", "forecast": "none", "settle": "none",
     "rights": "unknown", "limits": "no reliable licensed source wired"},
]
