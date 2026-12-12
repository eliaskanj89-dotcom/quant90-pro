# 24. Provider coverage and commercial-permissions matrix

Generated from `src/quant90/services/rights.py` (the enforcement registry) and `src/quant90/departments/COVERAGE`. Status vocabulary: permitted, permitted_conditions, research_only, pending, restricted, unknown. **Only permitted and permitted_conditions sources can feed a published entry**; the approval step blocks anything else, including sources not in the registry. A free download is not commercial permission. Not legal advice; permission requests are drafted in [doc 16](16-data-permission-requests.md) and **none has been sent**.

## Rights registry
| Source | Status | Licence | Attribution | Display | Redistribute | Store/train | Note |
|---|---|---|---|---|---|---|---|
| nflverse (schedules, results, lines) | **permitted_conditions** | CC BY 4.0 | Credit nflverse | yes with attribution | yes with attribution (no bulk resale planned) | yes | Betting lines inside have an unverified upstream origin: keep as research context. |
| nflverse team stats | **permitted_conditions** | CC BY 4.0 | Credit nflverse | yes with attribution | yes with attribution | yes |  |
| F1DB | **permitted_conditions** | CC BY 4.0 | Credit F1DB (f1db.com) | yes with attribution | yes with attribution | yes |  |
| FiveThirtyEight NBA Elo (frozen 2015) | **permitted_conditions** | CC BY 4.0 | Credit FiveThirtyEight | yes with attribution | yes with attribution | yes | Frozen in 2015: not a current data source. |
| openfootball Champions League | **permitted** | CC0 1.0 | none required | yes | yes | yes |  |
| openfootball league fixtures/results | **permitted** | CC0 1.0 | none required | yes | yes | yes | Results only; no odds. |
| International results (martj42) | **permitted** | CC0 1.0 | none required | yes | yes | yes |  |
| Retrosheet | **permitted_conditions** | Notice-based | Required Retrosheet notice must be shown | yes with notice | restricted by notice | yes |  |
| The Odds API | **permitted_conditions** | Commercial subscription terms | not required | yes (display) | no (no resale as a data product) | yes | Needs an API key (account). Verify the plan tier before launch. |
| Football-Data.co.uk | **pending** | No stated licence | credit the site | unclear: ask in writing | no | research only until answered | Permission request drafted in docs/16 (NOT SENT). |
| ClubElo | **pending** | Terms not confirmed | credit clubelo.com | unclear: ask | no | research only | Host unreachable from our infrastructure; own Elo is the replacement. |
| StatsBomb open data | **research_only** | Public Data User Agreement | credit and logo | no (research only) | no | research only | Needs a commercial licence for any paid use. |
| Tennis Match Charting Project | **research_only** | CC BY-NC-SA 4.0 | credit | no (non-commercial) | no | research only | Share-alike and non-commercial. |
| Sportmonks | **pending** | Commercial subscription | per contract | per contract | per contract | per contract | Not configured; no purchase without approval. |
| Sportradar splits | **pending** | Enterprise contract | per contract | per contract | per contract | per contract | Founder is sending the inquiry. |

## Sport coverage (implemented vs planned)
| Sport | Status | Competitions | Variables | Forecasting | Settlement | Rights | Limits |
|---|---|---|---|---|---|---|---|
| Football | **implemented** | Top-5 leagues 1993/94 to date (Football-Data), UCL (openfootball), internationals | results, 1X2 odds incl. Pinnacle close, Elo | yes (Elo, Poisson, Dixon-Coles; market wins) | yes (moneyline, totals, spreads) | mixed: openfootball CC0 ok; Football-Data and ClubElo pending | no lineups or injuries; Pinnacle close ends ~Jan 2026 |
| American football | **implemented** | NFL (nflverse) | scores, schedules, lines | two-way Elo (market wins) | yes | CC BY with attribution; upstream line origin unverified | no injuries |
| Basketball | **partial** | NBA Elo history to 2015 only | scores | two-way Elo (stale) | no live results source | CC BY (frozen data) | not a current source |
| Baseball | **partial** | MLB game logs (Retrosheet) | scores | two-way Elo | historical only | notice required | no live results feed |
| Formula 1 | **partial** | F1DB, Jolpica, OpenF1 | results, standings | none | none (no supported market) | F1DB CC BY; Jolpica/OpenF1 terms unreviewed | no forecasting |
| Tennis | **planned** | none usable commercially | - | none | none | Sackmann/MCP are non-commercial | no commercial source found |
| Ice hockey, MMA, boxing, cricket, rugby, golf, volleyball, handball, esports | **planned** | Cricsheet (cricket, ODbL) host blocked here; others none | - | none | none | unknown | no reliable licensed source wired |

## Per-source operating facts (as of 2026-12-10)
| Source | Mechanism | Update | Notes |
|---|---|---|---|
| Football-Data.co.uk | CSV downloads | weekly during season | Host redirects to bare domain; Pinnacle close ends ~Jan 2026 |
| openfootball | GitHub CC0 files | daily | results only |
| nflverse | GitHub release downloads | during season | lines have unverified upstream origin |
| F1DB / Jolpica / OpenF1 | files / REST APIs | per race | Jolpica caps page size at 100 |
| ClubElo | REST API | daily | connection times out from every cloud network we tried |
| The Odds API | REST, key required | live | free tier 500 credits/month; key not yet provided |
| StatsBomb open data | GitHub raw files | static | research only |
| FastF1, SportsDataverse, Sackmann | not integrated | - | Sackmann is CC BY-NC-SA; others need review before use |

## VSiN (checked 2026-12-12, homepage only)
The homepage does not state where splits come from, which books they cover, how far back history goes, or reuse terms. Navigation hints at DraftKings-specific splits (a `bookid=dk` parameter), which is an inference, not a statement. Treat as **Unknown** in the rights registry: not usable for commercial content, no scraping, and displayed percentages must not be assumed to represent the whole market or to identify professional bettors. Terms/permission request to be drafted for founder approval (not sent).
