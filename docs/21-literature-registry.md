# 21. Academic literature registry

**Verification standard.** An entry is `bibliography verified` only when authors, year, venue and pages were confirmed from a repository or index listing in this session (2026-12-10). **Findings were not extracted from full texts in this session**, so the findings column says what must be read, not what the paper concludes. Nothing here is cited as support for a QUANT90 claim. Peer-reviewed articles are separated from preprints; commercial claims and personal opinion are not part of this registry. Historical findings may not hold in current markets.

## A. Bibliography verified (peer-reviewed)
| # | Title | Authors | Date / venue | Link | Research question | Relevance to QUANT90 | Findings |
|---|---|---|---|---|---|---|---|
| 1 | Modelling association football scores and inefficiencies in the football betting market | Dixon, Coles | 1997, J. Royal Statistical Society C 46(2):265-280 | [Lancaster eprint](https://eprints.lancs.ac.uk/id/eprint/19492) | Poisson model with low-score dependence; tested against betting odds | Our Dixon-Coles baseline implements this family; it is not better than the market in our tests | to extract |
| 2 | The value of statistical forecasts in the UK association football betting market | Dixon, Pope | 2004, Int. J. Forecasting 20(4):697-711 | [RePEc](https://ideas.repec.org/a/eee/intfor/v20y2004i4p697-711.html) | Whether statistical forecasts add value against bookmaker odds | Direct precedent for our model-vs-market tests | to extract |
| 3 | Odds-setters as forecasters: the case of English football | Forrest, Goddard, Simmons | 2005, Int. J. Forecasting 21(3):551-564 | [RePEc](https://econpapers.repec.org/RePEc:eee:intfor:v:21:y:2005:i:3:p:551-564) | Quality of bookmaker odds as forecasts compared with statistical models | Benchmark logic: the market is the opponent | to extract |
| 4 | Sports forecasting: a comparison of the forecast accuracy of prediction markets, betting odds and tipsters | Spann, Skiera | 2009, J. Forecasting 28(1):55-72 | [RePEc](https://ideas.repec.org/a/jof/jforec/v28y2009i1p55-72.html) | Compares prediction markets, betting odds and tipsters | Tipsters are the closest academic analogue of a capper service | to extract |
| 5 | Efficiency of online football betting markets | Angelini, De Angelis | 2019, Int. J. Forecasting 35(2):712-721 | [RePEc](https://econpapers.repec.org/RePEc:eee:intfor:v:35:y:2019:i:2:p:712-721) | Efficiency across many bookmakers | Market-efficiency prior for the Q90 Market department | to extract |
| 6 | Information, prices and efficiency in an online betting market | Elaad, Reade, Singleton | 2020, Finance Research Letters 35 | [RePEc](https://ideas.repec.org/a/eee/finlet/v35y2020ics1544612319306440.html) | Price formation and efficiency in an online betting market | Price-behaviour research | to extract |
| 7 | Machine learning for sports betting: should model selection be based on accuracy or calibration? | Walsh, Joshi | 2024, Machine Learning with Applications (June); arXiv 2303.06021 | [arXiv listing via Bath](https://researchportal.bath.ac.uk/en/publications/machine-learning-for-sports-betting-should-model-selection-be-bas/) | Whether to select betting models by accuracy or by calibration | We already score by log loss and calibration, not accuracy | to extract |

## B. Named in the brief, not yet verified
Wunderlich and Memmert (betting-odds-based forecasting), Hegarty and Whelan (forecasting soccer with betting odds), and other work by the listed authors have **not** been located and checked. They are not cited anywhere. Action: search and verify before adding.

## C. Topics still to cover (no source verified yet)
Favourite-longshot bias (e.g. Shin; Snowberg and Wolfers), recency and sentiment biases, calibration methods, multiple-hypothesis control (e.g. Benjamini-Hochberg), overfitting and data leakage in sports ML, prospective validation, correlated outcomes in combined bets. Each needs a verified bibliographic entry before it is relied on.

## D. How QUANT90 applies the standards already
Chronological splits, walk-forward evaluation, an independent market benchmark, uncertainty intervals, preregistered criteria (doc 15) and a prospective archive. These are our own design choices, informed by the literature but not proof of validity.

## Verification pass 2026-12-12 (founder-supplied DOIs)
Resolver access: doi.org redirects worked; Crossref blocked by the session proxy; informs.org and Elsevier pages returned nothing usable.
| DOI | Status | What was actually read |
|---|---|---|
| 10.1093/oep/gpaf023 | Verified (title/author/journal only; abstract truncated) | Whelan, "Market structure and prices in online betting markets: theory and evidence", Oxford Economic Papers 78(1):90-113, 2026. Abstract opens by noting favourite-longshot bias in bookmaker odds. Findings not read. |
| PMC10306238 | Verified (summary read) | Dmochowski, "A statistical theory of optimal decision-making in sports betting", PLOS ONE 18(6):e0287601, 2023; NFL 2002-2022, 5,412 games; spreads explained 86% of median margin variability. Interpretation not used for profitability claims. |
| 10.1287/mnsc.2022.00456 | Unverified | Page unreachable |
| 10.1016/j.iref.2023.03.002 | Unverified | Elsevier redirect stub only |
| 10.1016/j.frl.2019.09.006 | Unverified | Elsevier redirect stub only |
| 10.1016/j.ijforecast.2019.08.009 | Unverified | page empty |
| 10.1287/deca.2013.0271 | Unverified | Page unreachable |
Not yet searched: Goto and Yamada, Jay Simon, Baker and McHale, Cortis. Do not cite unverified rows for findings.
