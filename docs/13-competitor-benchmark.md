# 13. Competitor benchmark and product upgrade

Method and limits. For each site I read its public homepage (as returned by a page-reading tool on 2026-12-10, which for several sites is a stored copy rather than a fresh load) and wrote down only what that page states. I did not log in, scrape, or read paid content. Deeper pages (match detail, pricing, methodology) were not all reachable, so cells marked "not seen" mean **not visible in what I read, not that the feature is absent**. Competitor sites are product references, not data sources: nothing from them is copied or ingested.

## Feature matrix (what each homepage showed)

| Site | Focus and sports | Navigation | Event discovery | Match/event detail | Predictions and method | Performance reporting | Free vs premium, price | Source |
|---|---|---|---|---|---|---|---|---|
| Dimers | US sports, soccer, tennis, golf, AFL, NRL | Sports, Tools, Dimers Pro, betting reviews | Per-league prediction pages | Projected win %, spread/line per sportsbook | States models estimate true probabilities and flag +EV bets; each pick shows implied probability and a confidence rating | No overall record on the page; a "Sweet Spots" table shows ROI per bet category without a stated period | 3 free best bets a day; Pro $29.99/month, 6 months $149.99, first year $199.99 | [dimers.com](https://www.dimers.com/) |
| Action Network | US sports betting media | Not fully visible | Public betting tables, previews | Not seen | Not seen | None on the page | Not seen | [actionnetwork.com](https://www.actionnetwork.com/) |
| Covers | Betting information, forums, contests, many sports | Sports, Odds, Picks, Betting, Promos, Forum | Team hubs with scores, matchups, injuries | Not seen | Expert, user and consensus picks | User picks ranked by units; no record for its own picks seen | Free to join; mostly affiliate and promo content | [covers.com](https://www.covers.com/) |
| Forebet | Football first, 12 other sports | Previews, Trends, Livescore, Injured players, Team comparison | Predictions by date, by league and country, per market | Probabilities, predicted score, average goals, trends | Says it uses mathematical algorithms and statistical models on historical data | No accuracy or track record seen on the page | Described as free | [forebet.com](https://www.forebet.com/) |
| BettingPros | NFL, NBA, NCAAF, MLB, NHL | Picks, Props, Odds, Tools, Research | Per-sport matchups and teams | Not seen | Expert picks, a "Sharp AI" panel | Advertises a 5-star NFL prop record (149-105, +42.0 units) it reports itself; leaderboards linked | Upgrade page exists, price not seen | [bettingpros.com](https://www.bettingpros.com/) |
| sport.dev | Football, rugby, NFL, basketball, baseball, hockey | About, Stats, Research, Changelog | Sport and league filters, matches, results, ladder | Win probability, likely scores | ML models; says they do not use bookmaker odds | Public stats: lifetime and 30-day hit rate by league, sport and confidence; lists biggest misses. Headline figure counts only calls at 60%+ | Free without an account; PRO tier named, price not seen | [sport.dev](https://sport.dev/) |
| FotMob | Football | Matches, Leagues, News | Followed teams and leagues, filters Live / On TV / By time | Not seen | None seen | None | No paid tier seen | [fotmob.com](https://www.fotmob.com/) |
| Sofascore | Football (500+ leagues) plus other sports | Today, Top players, Compare players/teams | Live/All filter, favourites | Minute-by-minute events, stats, odds movement, highlights | None | None | None seen; ads | [sofascore.com](https://www.sofascore.com/) |
| Flashscore | 30+ sports | Scores, News, Favourites, sport tabs | Countries then leagues, dates, pinned leagues | Stats, lineups, ratings, H2H, odds comparison | None | None | Ads, no paid tier seen | [flashscore.com](https://www.flashscore.com/) |
| OddsPortal | Odds comparison, ~30 sports | Odds, Dropping odds, Value bets, Archived results | By date and sport | Not seen | Community predictions | Not seen | Free; account for coupons | [oddsportal.com](https://www.oddsportal.com/) |
| FootyStats | Football, 60+ leagues | Today's stats, results | Daily fixtures | Over/under, BTTS, clean sheets, H2H, form, in-play timing | Tips built from its data | None seen | Not seen | [footystats.org](https://footystats.org/) |
| TeamRankings | US sports | Per-league menus | Daily matchups | Spreads, totals, injuries, efficiency links | "Objective" algorithmic predictions, method not described | A "Prediction Accuracy" page exists per league (not read) | Some content open, premium and Get Picks links, price not seen | [teamrankings.com](https://www.teamrankings.com/) |
| VegasInsider | US sports and betting content | Odds, Expert Picks, hubs per league | League hubs | Not seen | Expert picks | Handicapper records by profit and win % with sport and period filters | Locked picks behind Subscribe; price not seen | [vegasinsider.com](https://www.vegasinsider.com/) |

## What the strongest products do, and what QUANT90 took from it

| Pattern seen | Seen at | What QUANT90 now does | Where |
|---|---|---|---|
| Fixtures grouped by sport then competition, date stepper, one-tap team search | Flashscore, Sofascore, FotMob | Event centre with day stepper, sport buttons, competition filter, team search, grouped scoreboard rows; empty days point to the nearest day with data | `/events`, `/app/today` |
| One page per match with tabs | Sofascore, Flashscore | Event page with Summary, Form, Head to head, Market, Forecast | `/events/:id` |
| Recent form and head-to-head | Flashscore, FootyStats | Form chips (letters, not colour alone) and head-to-head using only matches before the event date | event page |
| Team pages | Sofascore, FotMob | Team page: last 10, home/away split, recent results, upcoming | `/teams/:sport/:name` |
| Plain-language reason for a forecast | Dimers | Numbered "How this estimate was made" with the ratings used and what the model cannot see | Forecast tab (VIP) |
| Public hit-rate record including misses | sport.dev | Tracker keeps losses; a public model-versus-market page lists every model including the ones that lose | `/model-record`, `/track-record` |
| Historical market view | OddsPortal | Stored stages per bookmaker with margin removed and movement between stages | Market tab (VIP) |
| Freshness and source honesty | none stood out | Every event page lists sources and says "historical, not live"; unavailable items are listed with the reason | all pages |

## Where QUANT90 deliberately differs
- No confidence stars or arbitrary scores. A forecast carries the measured gap to the market from our own backtest, currently **the market is better than our models**, and the page says so.
- A forecast for a finished match is labelled retrospective, built only from earlier results.
- No claim of an edge until validated out of sample (unchanged tracker rule).

## Gaps that stay open (and why)
| Wanted | Status |
|---|---|
| Live scores | Not provided. No licensed live feed and no budget; pages say "not live" |
| Injuries and lineups | Not available. Only StatsBomb lineups exist and they are research-only, so they cannot be shown on a paid site |
| Player profiles | Not available for team sports (no licensed player feed); tennis athletes exist in the database but have no page yet |
| Sport-specific depth | Football shows shots, corners, fouls, cards; NFL has EPA data in research; other sports show what the source gives. No new pages per sport yet |
| Historical odds movement over time | Football-Data gives two stages (pre-match snapshot and closing) with no timestamps; The Odds API snapshots begin when Elias adds the key |
| Forecasts for upcoming matches | The database has no scheduled club fixtures right now, so only retrospective forecasts are shown |
| Forecast coverage | Top-five-league football (Elo model) and NFL/baseball/basketball (two-way Elo with fixed parameters); other sports say "no forecast" |
| Competitor depth | Match pages, pricing pages and methodology pages of the 13 sites were mostly not read; matrix cells marked "not seen" need a manual look before any competitive claim |

## Commercial note
Football-Data.co.uk rights are still unresolved (docs/11), so the football event centre is fine for the free research preview but **football content cannot be sold** until written permission or a licensed feed is in place.
