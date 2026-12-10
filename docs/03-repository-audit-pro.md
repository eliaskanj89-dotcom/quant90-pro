# QUANT90 PRO: Repository Audit, Part 2

**Audit date: 9 Dec 2026.** This adds the repositories from the PRO brief to [01-repository-evaluation.md](01-repository-evaluation.md), which already covers soccerdata, statsbomb/open-data, mor64ph, strumideld-bit, penaltyblog and Samatuly. Those verdicts are unchanged.

## Method

- Shallow clones (last 30 commits; large blobs skipped), read as text only. **No external code was installed, imported or executed.**
- Metadata (stars, licence, last push, open issues) is from the GitHub search API on 9 Dec 2026. Latest PyPI versions are from `pip index versions` on the same day.
- Security: a static grep for shell execution, `eval`/`exec`, pickle/joblib loads, `verify=False`, unsafe `yaml.load`, browser-fingerprint impersonation and spoofed user agents. This is a first pass, not a full review.
- README performance claims were **not reproduced**.

## A. Football data and live scores

| Repository | Licence | Stars | Last push | Verdict |
|---|---|---|---|---|
| martj42/international_results | CC0-1.0 | 535 | 2026-11-23 | **Adopt as dataset.** International results since 1872, plus shootouts, scorers and former names. Clean CSVs, public domain |
| dcaribou/transfermarkt-datasets | CC0-1.0 (as declared) | 533 | 2026-09-05 | **Use with caution, historical only.** Updates paused; README says data stops at **6 July 2026**. The data is scraped from Transfermarkt, whose terms may not allow reuse, so the CC0 label covers the author's work, not necessarily the underlying data |
| rezarahiminia/livescoreFootball | ISC in package.json, no LICENSE file | 491 | 2026-09-08 | **Ideas only.** Node.js/MongoDB API. Good pattern: a separate listener writes normalised documents and the public API never calls upstream during a request. Upstream provider isn't named. No usable Python code |
| manucabral/EasySoccerData | MIT | 53 | 2026-11-08 | **Do not use.** Pulls from Sofascore, 365Scores, Goaloo, BeSoccer and Transfermarkt internal endpoints, using `curl_cffi` to **impersonate Chrome/Safari TLS fingerprints**. That's circumventing the sites' controls, not an authorised feed |
| Simatwa/livescore-api | MIT | 4 | 2025-06-25 | **Do not use.** Calls `prod-public-api.livescore.com` (an internal app endpoint) with a spoofed mobile user agent. Last push 18 months ago |
| goalise/football-api | MIT | 0 | 2026-11-19 | **Candidate commercial provider, not a code dependency.** The repo is just example clients for Goalise's paid API ($15/$30/$50 a month per its README; 7-day trial needs a card). Created 19 Nov 2026 with 0 stars, so it's an unproven vendor. Its coverage endpoint is keyless, so we can test it safely |

## B. Football analysis

| Repository | Licence | Stars | Last push | Verdict |
|---|---|---|---|---|
| GeorgiosLymperis/football-predictor | MIT | 2 | 2026-12-08 | **Best reference in this batch.** Football-Data.co.uk data; hierarchical Bayesian DC (PyMC), Elo+XGBoost, logistic, MLP, ensemble; walk-forward RPS **benchmarked against naive baseline and de-vigged market**; a model is promoted only if it beats the baseline; MLflow tracking. Its own example output shows the market's RPS (0.1939) beating the ensemble (0.1958). Re-implement ideas; MIT allows code reuse with attribution |
| nineshoot/arsims-soccer-analysis | **None** | 4 | 2026-12-09 | **Ideas only.** penaltyblog DC + Football-Data.co.uk on a GitHub Actions cron that logs predictions before kick-off and grades against the market. A good model of our scheduled job. No licence, so no code reuse. Its README image is labelled "synthetic demo data", which is the labelling discipline we want |
| serayd61/football-predictions-open-data | CC-BY-4.0 | 1 | 2026-12-08 | **Possible external benchmark only.** A third-party model's 1X2 forecasts for 1,877 settled matches (Jun to Dec 2026). The CSV has kick-off time but **no prediction timestamp**, so we can't verify that forecasts were logged before kick-off. Useful for comparison, not as ground truth |
| tom-draper/pldashboard | MIT | 51 | 2026-10-02 | **Dashboard ideas only.** SvelteKit + MongoDB with football-data.org data and the FPL API. A different stack from ours (Streamlit) |
| Oloyededaniel/Football_Analyzer | **None** | 0 | 2026-07-22 | **Do not use.** TypeScript/Express, 3 commits, no licence. Uses TheSportsDB, football-data.org and an unofficial FC25 ratings API |

## C. Infrastructure

All seven are mature, actively maintained and permissively licensed. They're suitable as pinned dependencies.

| Repository | Licence | Stars | Last push | Latest PyPI | Role in QUANT90 |
|---|---|---|---|---|---|
| modelcontextprotocol/python-sdk | MIT | 25.1k | 2026-12-01 | `mcp` 2.3.0 | **Adopt.** Official SDK for the local MCP server (FastMCP style, typed tools) |
| anthropics/skills | Apache-2.0 per skill (README); repo-level licence not declared | 206k | 2026-12-04 | n/a | **Reference.** Format and patterns for QUANT90's Claude skills. Its README says the skills are for demonstration and education. We write our own skills |
| duckdb/duckdb | MIT | 43.9k | 2026-12-09 | 2.0.1 | **Adopt** for the analytical store (Parquet history, backtests). Postgres stays the system of record |
| PrefectHQ/prefect | Apache-2.0 | 24.3k | 2026-12-09 | 3.9.6 | **Adopt** for scheduled flows, retries and caching |
| mlflow/mlflow | Apache-2.0 | 29.2k | 2026-12-09 | 3.18.1 | **Adopt** for experiment tracking and the model registry. Heavy install, so it lives in the dev/train image only |
| streamlit/streamlit | Apache-2.0 | 46.7k | 2026-12-09 | 1.68.0 | **Adopt** for the dashboard |
| unionai-oss/pandera | MIT | 4.6k | 2026-12-08 | 0.36.0 | **Adopt** for dataframe schema validation at every adapter boundary (supports Polars) |
| optuna/optuna | MIT | 15.2k | 2026-12-09 | 5.1.0 | **Adopt** for hyperparameter search, inside walk-forward folds only |

The high open-issue counts on large projects (MLflow 2,336, DuckDB 1,132) reflect their size, not neglect. Every dependency is pinned with hashes, and `pip-audit` runs in CI.

## D. Additional repositories and official SDKs found

| Item | Licence | Notes |
|---|---|---|
| PySport/kloppy | BSD-3 | Standardises event and tracking data across providers. Use for the tactical agent |
| ML-KULeuven/socceraction | MIT | SPADL and VAEP/xT action values. Use for player and tactical features |
| hudl/statsbombpy | not declared | Official StatsBomb loader. Read the licence before adopting |
| Sportradar MCP server and Postman collections | vendor | Exist for Sportradar APIs, including betting splits. Enterprise access only |
| openfootball/* | CC0 | Public-domain fixtures and results; secondary cross-check source |

No official Python SDKs were found for API-Football, Sportmonks or The Odds API that we'd want to depend on. Thin `httpx` clients we write ourselves are easier to review and pin.

## E. Security findings in this batch

| Repo | Finding |
|---|---|
| dcaribou/transfermarkt-datasets | `subprocess.run(..., shell=True)` in the scraper; `os.system("dvc pull ...")` in Streamlit utils; `yaml.load(..., yaml.Loader)` (unsafe loader) |
| GeorgiosLymperis | `subprocess.check_output` for git metadata (low risk); spoofed `Mozilla/5.0` user agent to download Football-Data.co.uk files |
| EasySoccerData | Browser TLS impersonation (`curl_cffi`), proxy support |
| Simatwa/livescore-api | Spoofed Chrome mobile user agent against an internal endpoint |

## F. Updated conclusions

1. **There's no reusable, authorised live-score code on GitHub.** Every free live-score library in the list scrapes internal app endpoints, often while impersonating browsers. Live data has to come from a paid, licensed API.
2. **The free historical backbone is solid:** Football-Data.co.uk (results, match stats, opening and closing odds), martj42 (internationals), StatsBomb open data (events and xG for selected competitions), and Transfermarkt datasets frozen at July 2026.
3. **Honest benchmarks keep agreeing:** GeorgiosLymperis, mor64ph and Samatuly all show the de-vigged market at or ahead of their models. QUANT90's reports will lead with that comparison.
4. **The infrastructure choices in the brief are sound.** All are mature and permissively licensed.
