# Sport-specific models, 2026-12-10

Walk-forward: each test season (NFL) or year (tennis) is predicted by a model fitted only on earlier
seasons; features use only games completed before each event. Differences are mean per-event log-loss
gaps (positive = first model worse) with 95% bootstrap intervals clustered by date.

## NFL: Elo + EPA vs the closing moneyline
Test seasons 2015-2026, n = 3081 games (ties excluded). Features: Elo + EW offensive and defensive EPA/play (half-life 8 games), prior games only.
Success rate: unavailable: needs play-by-play, not in nflverse team-stat files.

| model | log loss | Brier | ECE |
|---|---|---|---|
| p_elo | 0.6343 | 0.2220 | 0.0269 |
| p_elo_epa | 0.6330 | 0.2214 | 0.0277 |
| p_market | 0.6105 | 0.2114 | 0.0145 |

**p_elo_minus_p_market**: +0.0239 [+0.0157, +0.0312] p_market better

**p_elo_epa_minus_p_market**: +0.0225 [+0.0149, +0.0296] p_market better

**epa_adds_to_elo**: -0.0014 [-0.0022, -0.0005] 

**epa_adds_to_elo**: -0.0014 [-0.0022, -0.0005] (negative = EPA helps)

Reading: EPA gives a small, statistically clear improvement over Elo alone, but the de-vigged closing
moneyline is still clearly better than both. No betting edge is shown.

## Tennis: surface Elo and serve/return (Match Charting Project)
Test years 2024-2026, n = 2295 matches. Benchmark: no free licensed tennis odds; compared with overall Elo and a 50/50 baseline.
Caveat: Charted matches are a non-random sample (big matches, popular players); ratings see only charted matches.

| model | log loss | Brier | ECE |
|---|---|---|---|
| p_coin | 0.6931 | 0.2500 | 0.0037 |
| p_elo | 0.5933 | 0.2041 | 0.0249 |
| p_surface_elo | 0.5911 | 0.2034 | 0.0277 |
| p_surface_elo_serve_return | 0.5910 | 0.2034 | 0.0285 |

**p_coin_minus_p_elo**: +0.0998 [+0.0866, +0.1130] p_elo better

**p_surface_elo_minus_p_elo**: -0.0022 [-0.0061, +0.0017] no clear difference

**p_surface_elo_serve_return_minus_p_elo**: -0.0024 [-0.0062, +0.0016] no clear difference

Reading: Elo is far better than a coin flip; surface Elo and serve/return features show no clear gain
over overall Elo on this sample. With no licensed tennis odds, no market comparison is possible.
