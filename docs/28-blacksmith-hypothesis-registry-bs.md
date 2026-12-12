# Blacksmith hypothesis registry BS-001 to BS-020

Source of truth for tested items: `research/blacksmith/results/results.json` (holdout, football top-5, Pinnacle close). Full CSV with every required field: `research/blacksmith/investigation/blacksmith_hypothesis_registry_BS.csv`. Hypotheses are research questions, not betting rules. Allegations that bookmakers, referees or judges fix outcomes from prices or bet shares are rejected as unsupported and not modelled.

Honesty notes: BS-003 and BS-012 come from the founder's description of transcripts this team has not seen. We have not located the exact wording, so the claims are not quoted and the draw odds range is not hardcoded anywhere. Send those transcripts to ground them.

| ID | Hypothesis | Status | Evidence in one line |
|---|---|---|---|
| BS-001 | Public sentiment and market pricing | inconclusive (proxy) | Proxy only: opponents of prior top-3 +1.7% holdout (CI -5.9 to +9.4), not significant |
| BS-002 | Public underdog pricing | untestable (splits); price proxy consistent with FLB | Underdogs lose more than favourites at Pinnacle close (-5.6% vs -1.1%, holdout): consistent with favourite-longshot bias, not a splits test |
| BS-003 | Elite competitor comeback probabilities | not tested; claim wording unverified | - |
| BS-004 | Niche market efficiency | not supported (one smaller league) | Greek close as well calibrated as top 5 (slope 1.008, CI 0.91-1.11) |
| BS-005 | Reverse line movement | not supported (price part); true RLM untestable | Open-to-close drift coefficient 0.10 (SE 0.14), no extra info |
| BS-006 | Historical sample length | partly supported (stand-alone only) | Adds nothing once closing price known (+0.00002) |
| BS-007 | Home and away performance | not separately tested | - |
| BS-008 | Incremental value of head-to-head | contradicted | Slightly worse log loss (0.56962 v 0.56927); underdog+H2H rule lost money both periods |
| BS-009 | Stylistic compatibility | not tested | - |
| BS-010 | Starting lineup changes | not supported (small research-only sample) | Top-xG player not starting: -3.0% ROI (CI -17.3 to +12.3, n=718) |
| BS-011 | Combining independent information sources | not supported so far | Market + 20-match form LL 0.9655 vs market 0.9635 |
| BS-012 | Draw market pricing | queued: pre-register bands and test once on holdout | - |
| BS-013 | Favourite-longshot bias | contradicted as stated (bias reverses his conclusion) | Our data: underdogs -5.6% vs favourites -1.1%; the bias exists but his inference "value on underdogs" is the opposite |
| BS-014 | Recency bias | not tested | - |
| BS-015 | Expected goals and finishing variance | not tested | - |
| BS-016 | Fixture congestion and fatigue | not tested | - |
| BS-017 | Ticket percentage versus handle | untestable | - |
| BS-018 | Competition liquidity and efficiency | not supported (one league) | see BS-004 |
| BS-019 | Quality of opposition | indirectly tested | Elo includes opponent quality implicitly; still loses to the market |
| BS-020 | Subjective probability calibration | unverifiable; third-party record negative | MMA Prophecy: 32 picks, -7.0u, ROI -21.8% (flat 1u) |
