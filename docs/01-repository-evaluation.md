# QUANT90: Repository Evaluation Report

**Phase 1 deliverable. Audit date: 9 Dec 2026.**

## Method

- Each repository was shallow-cloned (last 50 commits) into an isolated scratch folder and read as text. **No external code was installed, imported or executed.** Nothing from these repositories is in QUANT90 yet.
- Metadata (stars, forks, licence, last push) comes from the GitHub search API on 9 Dec 2026.
- Security checks were a static grep for `pickle`/`joblib.load`, `eval`/`exec`, `subprocess`/`os.system`/`shell=True`, `verify=False`, `yaml.load`, and hard-coded keys. This is a first pass, not a full security review.
- Performance numbers quoted below are **what each README claims**. None were reproduced. Reproducing them would mean running their code, which this phase rules out.
- `statsbomb/open-data` was not cloned (it is several GB of JSON). It was checked through its GitHub page.

## Summary

| Repository | Licence | Stars | Last push | Maturity | Verdict |
|---|---|---|---|---|---|
| martineastwood/penaltyblog | MIT | 253 | 2026-11-28 | Mature library, 6 authors, large test suite | **Adopt as pinned dependency** (models, de-vig, metrics) |
| probberechts/soccerdata | Apache-2.0 | 2,160 | 2026-12-08 | Mature, 9 recent authors | **Adopt selectively**, only for sources whose terms allow it, behind our own adapter |
| statsbomb/open-data (now hudl/open-data) | Custom (LICENSE.pdf), attribution required | ~3.7k | active | Official dataset | **Adopt as dataset** for event data, xG, formations; attribution in UI and reports |
| Samatuly/football-predictor | MIT | 2 | 2026-11-15 | Single author, v0.1.0 pre-release, has tests | **Reference only**: clean DC / Elo-Poisson / de-vig / JSONL ledger. Re-implement, credit idea |
| Kevinbeltran123/sports-forecasting-platform | MIT | 0 | 2026-10-06 | Large (517 .py, ~2,750 tests claimed), single author, 2 commits visible | **Reference only** for walk-forward assertions, nested OOF stacking, calibration selection, prediction locks |
| mor64ph/football-analytics-engine | **None** | 0 | 2026-09-19 | 2 authors, 3 commits | **Ideas only, no code** (no licence = all rights reserved). Best honest-benchmark README |
| yukunai/football-predictor | **None** | 3 | 2026-05-31 | Single commit, 11,660-line `predict.py` | **Ideas only, no code** (no licence). Useful data-health and shrinkage ideas |
| Genofldn/football-prediction | **None** | 2 | 2026-06-26 | 2 commits | **Do not use.** No licence, plus methodology and security concerns |
| strumideld-bit/Football-Prediction-skill | MIT | 0 | 2026-09-08 | 2 commits, stdlib only | **Do not use data layer.** Calls FotMob's private endpoints. "Support score" idea worth noting |

## Per-repository findings

### 1. martineastwood/penaltyblog (MIT, v1.13.2)
- **Scope:** Poisson, Dixon–Coles, bivariate Poisson, negative binomial, zero-inflated Poisson, Weibull copula, Bayesian and hierarchical Bayesian goal models; implied-probability (de-vig) methods; RPS, Brier, ignorance score; Elo, Pi and Colley ratings; a backtest module; Kelly sizing.
- **Quality:** ~50 test files covering each model and metric. Active maintenance (last commit 23 Nov 2026). Typed stubs, mypy config.
- **Dependencies:** heavy and unpinned in `pyproject.toml` (plotly, kaleido, ipywidgets, statsbombpy, `wrapper-tls-requests`, `socks`). Compiles Cython extensions at install. We would pin an exact version and hash in a lock file.
- **Security:** `BaseModel.load` uses `pickle.load`. We will never load pickles from outside our own artefact store. `wrapper-tls-requests` mimics browser TLS fingerprints for its scrapers; we will not use penaltyblog's scrapers.
- **Methodology:** textbook implementations with time-decay weighting (`xi`). Suitable as an **independent cross-check** of our own Poisson/DC code, not a black box.
- **Plan:** depend on it for models, de-vig and metrics; keep our own thin implementations of Poisson and DC as a test oracle so a library change is caught.

### 2. probberechts/soccerdata (Apache-2.0)
- **Scope:** scrapers for ClubElo, ESPN, FBref, Football-Data.co.uk, Sofascore, SoFIFA, Understat, WhoScored, returning tidy DataFrames.
- **Quality:** well maintained, test per source, but README says plainly that scrapers break when sites change.
- **Dependencies:** `seleniumbase` (browser automation) and `wrapper-tls-requests`. The proxy option supports **Tor**.
- **Terms:** README puts ToS compliance on the user. Several targets (FBref/Sports Reference, WhoScored/Opta, Sofascore) restrict automated scraping. Using Tor or fingerprint spoofing to get past limits conflicts with our "respect provider terms" rule.
- **Plan:** use only for sources whose terms allow it (Football-Data.co.uk CSVs, ClubElo API). Wrap behind QUANT90's adapter interface so each source records origin, timestamp and freshness. Proxy and Tor options stay disabled. Apache-2.0 needs the NOTICE and licence kept if we vendor any code (we won't; dependency only).

### 3. statsbomb/open-data
- **Scope:** free event data (with shot xG, lineups, formations) for selected competitions. The repo now lives at `hudl/open-data`.
- **Terms:** attribution required ("state the data source as StatsBomb and use our logo"). Licence is a PDF that was not reviewed in full in this pass. **Action before ingestion:** read LICENSE.pdf for commercial-use limits.
- **Limits:** coverage is selected competitions and seasons, not a live feed. Good for xG and tactical model research, not for daily fixtures.

### 4. Samatuly/football-predictor (MIT)
- **Strengths:** small, readable core: Dixon–Coles with time decay, Elo→Poisson, proportional and power de-vig, append-only JSONL ledger, walk-forward backtest with tuning on 2005–09 only. README states its own limitation: on a 9-match live sample the bookmaker beat the model.
- **Weaknesses:** international matches only; 2 stars, one author, pre-release. Claimed metrics (DC 1X2 log-loss 0.8748 on 15,685 matches) are unverified. `breakdown.py` shells out to a headless browser to render PDFs.
- **Plan:** reference design for odds maths and ledger. Our implementations are written independently and tested against known closed-form values.

### 5. Kevinbeltran123/sports-forecasting-platform (MIT)
- **Strengths:** the most complete architecture of the set: Pydantic-validated ingestion (API-Football, The Odds API, Sportmonks), walk-forward CV that **asserts every train date precedes every test date**, nested out-of-fold stacking, Platt/isotonic choice by sample size, bootstrap CIs on Brier, CLV tracking, SHA-256 "locked" pre-kick-off predictions.
- **Concerns:** 517 Python files but only 2 visible commits (likely squashed import), so history and review can't be judged. Very heavy dependency set (PyMC, NumPyro, CatBoost, Supabase, Telegram, Anthropic). Loads `joblib` artefacts. Includes an "edge threshold" and Telegram alerting oriented toward bet signals, which we will not copy.
- **Plan:** adopt the **ideas** (date assertions, hashed prediction locks, calibrator selection). MIT would allow copying with attribution, but the codebase is too large to review line-by-line, so we re-implement the small pieces we need.

### 6. mor64ph/football-analytics-engine (no licence)
- **Strengths:** the most honest README: reports that bookmaker closing odds beat its Elo model (log loss 0.9611 vs 0.9932 on 3,504 matches), that market blending gave the model weight 0.00, and that lineup data added nothing measurable. Features use `shift(1)` before rolling windows, with a comment showing the wrong version.
- **Concerns:** **no licence**, so we may not copy code. Several `requests` calls use `verify=False` (TLS disabled). Loads pickles. Databricks dependency.
- **Plan:** use its results as a **sanity benchmark**: if our club model claims to beat closing odds by a wide margin, suspect leakage first.

### 7. yukunai/football-predictor (no licence)
- **Strengths:** data-health ideas: per-league coverage tiers, "safety shrinkage" toward base rates for thin history, stale data or missing xG; `as_of` cut-offs in the DC fit; prediction audit table.
- **Concerns:** no licence; one commit; an 11,660-line `predict.py`; scrapes FBref, ESPN and Wikipedia.
- **Plan:** ideas only (coverage tiers, shrinkage when inputs are weak). That maps to our abstain rule.

### 8. Genofldn/football-prediction (no licence)
- **Concerns:**
  - No licence.
  - `run_pipeline.py` runs commands with `subprocess.run(cmd, shell=True)`, and `collect_all_pro.py` uses `os.system` with string-built commands.
  - Pre-match form and H2H filter on `fixture_id < fid` rather than kick-off time; provider IDs are not guaranteed chronological (postponements), so this can leak.
  - Injury counts and news sentiment as features risk look-ahead unless snapshotted pre-match; the code was not confirmed to do that.
  - Headline metric is **accuracy**, and the README calls 53% 1X2 accuracy "competitive with the betting market" without a market benchmark.
  - Flags "value bets" at a 4-point edge over de-vigged odds, which treats disagreement as opportunity.
- **Plan:** do not use. Kept as a list of pitfalls for our test suite.

### 9. strumideld-bit/Football-Prediction-skill (MIT)
- **Strengths:** stdlib-only; keeps odds structurally out of the model; a 0–100 "support score" for how much sample supports a call.
- **Concerns:** data comes from FotMob's internal `/api/data` endpoints with spoofed `Referer` headers. That isn't an authorised API.
- **Plan:** adopt the support-score idea as part of our uncertainty/abstain output. No code.

## Additional repositories found

| Repository | Licence | Stars | Last push | Possible use |
|---|---|---|---|---|
| hudl/statsbombpy | not declared on GitHub | 761 | 2026-12-07 | Official loader for StatsBomb open data. Check licence before use |
| ML-KULeuven/socceraction | MIT | 834 | 2026-10-18 | SPADL event standardisation, VAEP/xT for player and tactical features |
| PySport/kloppy | BSD-3-Clause | 575 | 2026-12-06 | Standardises event and tracking data across providers |
| ML-KULeuven/soccer_xg | Apache-2.0 | 262 | 2024-06-04 | xG model training. Stale; reference only |
| openfootball/worldcup.json and related | CC0-1.0 | 486 | 2026-12-01 | Public-domain fixtures and results |
| opisthokonta/goalmodel (R) | none declared | 117 | 2024-03-30 | Methodology reference for goal models only |

No maintained open-source repository with **genuine football betting-split data** was found. Ticket and money percentages are a commercial data problem, covered in the provider comparison (next deliverable).

## Cross-cutting conclusions

1. **Licensing:** only penaltyblog (MIT), soccerdata (Apache-2.0), socceraction (MIT) and kloppy (BSD-3) are candidates for actual dependencies. Three of the nine named repos have no licence and contribute ideas only.
2. **Scraping:** most open projects get data by scraping sites that restrict it. QUANT90 will prefer licensed APIs and openly licensed datasets, and each adapter will carry a recorded terms-of-use status.
3. **The market is hard to beat.** Every repo that benchmarked honestly against closing odds (mor64ph, Samatuly) found the market better. Our default expectation, and our reporting, should reflect that.
4. **Leakage is the main methodology risk.** Required controls: timestamp-based (not ID-based) cut-offs, `as_of` snapshots for injuries/news/odds, train-before-test assertions in every backtest fold.
5. **Pickle safety:** never load model artefacts we didn't produce; store models with a content hash and refuse mismatches.

## Not verified in this phase

- None of the README performance claims.
- Full contents of StatsBomb LICENSE.pdf.
- Transitive dependency CVEs (to run `pip-audit` on our own lock file once dependencies are chosen).
- Whether each scraped site's terms permit our use. Checked per adapter before it is built.
