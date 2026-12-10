# QUANT90 PRO: Data Provider Feasibility and Cost Estimate

**Research date: 9 Dec 2026.** Prices come from provider pages read on that date unless marked otherwise. **No provider has been called or tested yet.** Every row below is "documented", not "verified working". Prices change, so they get confirmed at sign-up.

## 1. Requirement-by-requirement feasibility (top 5 European leagues)

| Requirement | Best authorised source(s) | Free? | Feasibility |
|---|---|---|---|
| Historical fixtures and results | Football-Data.co.uk CSVs (1993/94 on); martj42 for internationals | Yes | **High** |
| Historical opening and closing odds | Football-Data.co.uk (10+ books from 2000/01; Pinnacle and market-average closing from 2005/06; Asian handicap) | Yes | **High** for 1X2, O/U 2.5 and AH; none for props |
| Timestamped intraday odds history | The Odds API historical (5-min snapshots from June 2020, featured markets; extra markets from May 2023) | Paid | **High** for 1X2, handicap and totals |
| Live and upcoming odds, many bookmakers | The Odds API; Sportmonks Odds add-on (50+ books, 150+ markets per its page) | Paid | **High** |
| Live scores, events, clock, cards, subs, VAR, lineups, stats | API-Football or Sportmonks | Paid for useful limits | **Medium-high.** VAR, stoppage time and event-correction detail vary by provider; to be tested |
| Injuries and suspensions | API-Football, Sportmonks | Paid | **Medium.** Coverage and timeliness need testing |
| Confirmed lineups | API-Football, Sportmonks (about an hour before kick-off) | Paid | **High** for top 5 |
| Predicted lineups | Sportmonks (if offered on plan); otherwise not available | Paid | **Low.** Will be labelled "predicted" and never treated as confirmed |
| xG (team and player) | Sportmonks xG add-on; StatsBomb open data (selected competitions, historical) | Partly | **Medium.** Understat and FBref are scraping-only, so excluded |
| Shots, corners, cards, fouls | Football-Data.co.uk (historical); API-Football/Sportmonks (live) | Partly | **High** |
| Player-level statistics | API-Football, Sportmonks; StatsBomb open data | Paid | **Medium** |
| Referee statistics | Derived from match records that include the referee (Football-Data.co.uk has it for English leagues; APIs for others) | Partly | **Medium** |
| Formations and tactical data | Lineup formation from APIs; event data from StatsBomb open data (via kloppy/socceraction) | Partly | **Medium** for formations, **low** for live tactical metrics |
| Rest days, congestion, travel | Derived from fixtures and stadium coordinates (openfootball/Wikidata, CC0) | Yes | **High** |
| Weather | Open-Meteo (free for non-commercial use, CC BY 4.0; historical API needs a paid plan for commercial use) | Yes for personal research | **High** |
| News | Official club and league RSS feeds; Sportmonks News add-on (from €99/mo) | Partly | **Medium.** Stored as source-attributed items; no claims from unverified social posts |
| **Betting splits (ticket % and money %)** | Sportradar Betting Insights (states "several soccer competitions", 150+ books; enterprise access via sales) | No | **Low.** See section 3 |

## 2. Provider comparison

| Provider | What it covers | Price (as published) | Terms notes | Status |
|---|---|---|---|---|
| **Football-Data.co.uk** | Results, match stats, opening and closing odds, 22+ European divisions | Free CSV downloads | No API; updated weekly. Licensing/redistribution not stated, so attribute and don't redistribute raw files | Primary historical source |
| **The Odds API** | Pre-match and live odds; US/UK/EU/AU/DE regions; 1X2, handicaps, totals; props for some books | Free 500 credits/mo; $30 (20K); $59 (100K); $119 (5M); $249 (15M). Historical needs a paid plan | Credits, not requests: one call costs markets × regions | Primary odds source |
| **Sportmonks** | Fixtures, live, lineups, injuries, stats; add-ons for odds, xG, news | Starter €29/mo (5 leagues), Growth €99 (30), Pro €249 (120). Odds & Predictions bundle €15; xG & Pressure bundle €24; Premium Odds from €129; historical from €29 one-time | 14-day trial on paid plans; one trial per user | Primary live/stats candidate |
| **API-Football (API-Sports)** | Fixtures, live, events, lineups, injuries, stats, odds | Free 100 req/day; Pro 7,500/day. Its pricing page doesn't show prices; a competitor's page says Pro is $19/mo (**unverified**) | Terms of use not read yet | Alternative/backup to Sportmonks |
| **football-data.org** | Fixtures, results, standings, some lineups | Free tier 10 req/min; paid tiers 30 to 60 req/min (prices not shown) | Limited stats depth | Cross-check source for scores |
| **Goalise** | Live scores, lineups, events, injuries, odds (per its README) | $15 / $30 / $50 per month (per its README) | New vendor (Nov 2026), unproven | Test later via its keyless coverage endpoint |
| **StatsBomb open data** | Event data with xG, lineups, formations for selected competitions | Free | Attribution and logo required; LICENSE.pdf still to read | Tactical and xG research |
| **Betfair Historical Data** | Exchange prices (Basic free at 1-minute granularity; Advanced/Pro paid) | Basic free | **Needs a Betfair account**, which conflicts with your "no bookmaker accounts" rule. Not proposed unless you decide otherwise |  Excluded for now |
| **Sportradar** | Everything, including betting splits | Enterprise quote | Contract required | Only realistic splits source |
| **Pinnacle API** | — | — | Public access closed in 2025 (per secondary sources). Third-party "Pinnacle odds" resellers look unauthorised | Excluded; use Pinnacle **closing** columns from Football-Data.co.uk instead |
| **Open-Meteo** | Weather forecast and history | Free non-commercial | CC BY 4.0 attribution | Weather source |

**Excluded because they rely on scraping or impersonation:** Understat, FBref, WhoScored, Sofascore, FotMob, 365Scores, Livescore.com internal API, Transfermarkt live pages, Apify "betting splits" and "Pinnacle odds" scrapers.

## 3. Betting splits: honest assessment

- Public ticket and money percentages come mostly from **US sportsbooks** (via Action Network, VSiN, Sportradar and others), and US soccer betting volume is small and skewed toward big events. The splits may say little about European markets.
- The only licensed feed found that names soccer is **Sportradar Betting Insights**. Its docs say "several soccer competitions" without naming them, and access requires contacting sales.
- The Apify actors that sell Action Network splits are **scrapers**, not licensed data. We won't use them.
- **Recommendation:** build the splits agent and schema now, with status `unavailable`. Don't budget for splits until Sportradar (or another licensed vendor) confirms which competitions and books are covered, and the price. Until then, every splits panel shows "No licensed data source configured."

## 4. Cost scenarios (monthly, excluding tax)

| Scenario | Components | Approx. cost | What you get |
|---|---|---|---|
| **A. Research only (free)** | Football-Data.co.uk, martj42, StatsBomb open data, Open-Meteo, The Odds API free tier, football-data.org free | **€0** | Full historical backtesting with real closing odds; daily pre-match reports with limited current odds; no live scores, injuries or lineups |
| **B. MVP live (recommended)** | A + Sportmonks Starter (€29) + Odds & Predictions bundle (€15) + The Odds API 20K ($30, about €28) | **About €72/mo** | Live scores, events, lineups and injuries for 5 leagues; multi-book current odds; 5-min historical odds snapshots |
| **C. Extended** | Sportmonks Growth (€99) + odds (€15) + xG (€24) + The Odds API 100K ($59, about €56) + historical one-time (from €29) | **About €194/mo** + one-off | 30 leagues, xG, richer odds history |
| **D. With splits** | C + Sportradar Betting Insights | **Quote needed** (enterprise) | Splits for whatever soccer competitions Sportradar confirms |

Currency conversions are approximate. Infrastructure is not included: it can run locally or on a small VM, which I'll estimate with the architecture once you decide where it runs.

## 5. Recommended MVP data plan

1. Build and validate everything on **scenario A** first: the historical database, models and backtesting laboratory don't need paid data.
2. Add **Sportmonks Starter + odds** (or API-Football as an alternative) on its free trial, and test it against Football-Data.co.uk and football-data.org before paying.
3. Add **The Odds API** paid tier when live odds history is needed.
4. Treat splits as a separate procurement decision.

## 6. To verify before any purchase

- API-Football's actual prices and terms of use.
- Sportmonks: whether the Starter plan includes injuries, predicted lineups and VAR events for the chosen leagues.
- The Odds API: which bookmakers actually quote soccer, and the credit cost of historical calls.
- Redistribution limits for every provider (relevant if the dashboard is ever shared).

## Sources

- [API-Football pricing](https://www.api-football.com/pricing), [TheStatsAPI vs API-Football (competitor page)](https://www.thestatsapi.com/blog/thestatsapi-vs-api-football)
- [Sportmonks plans and pricing](https://www.sportmonks.com/football-api/plans-pricing)
- [The Odds API](https://the-odds-api.com/)
- [football-data.org API policies](https://docs.football-data.org/general/v4/policies.html)
- [Football-Data.co.uk summary](https://sports-models-kb.pages.dev/football-data-co-uk)
- [Sportradar Betting Insights overview](https://developer.sportradar.com/insights/v2/reference/betting-insights-overview), [Soccer Betting Splits v1](https://developer.sportradar.com/docs/read/betting_insights/Soccer__Betting_Splits_v1)
- [Playbook API](https://www.playbook-api.com/), [Apify Action Network splits actor](https://apify.com/neverempty/action-network-betting-splits)
- [Betfair historical data sources](https://betfair-datascientists.github.io/modelling/dataSources)
- [Pinnacle public API shutdown (dev.to)](https://dev.to/ryankr/pinnacle-killed-its-public-api-heres-how-to-get-pinnacle-odds-in-2026-with-code-39pe), [odds-api.io note](https://odds-api.io/blog/pinnacle-api-shutdown-alternatives)
- [Open-Meteo pricing](https://open-meteo.com/en/pricing)
- [Goalise football-api README](https://github.com/goalise/football-api)
