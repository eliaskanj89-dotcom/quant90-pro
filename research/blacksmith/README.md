# Blacksmith claims laboratory

An independent, paper-only test of publicly stated betting claims by Ben Potter (Blacksmith Bets).

| File | What it is |
|---|---|
| `claims.json` | Claim database: wording, timestamped source link, publication date, status, supporting and contradicting evidence |
| `PREREGISTRATION.md` | Hypotheses and tests, written before any test ran |
| `FINDINGS.md` | Results and limitations |
| `data/MANIFEST.csv` | Source URL and SHA-256 for every data file (all verified against football-data.co.uk) |
| `src/lab.py` | Deterministic analysis (fixed seed). Verifies checksums before running |
| `tests/test_lab.py` | Unit tests: odds maths, logistic fit, no-lookahead checks for H2H, form and Elo |
| `results/results.json` | Full numeric output |

## Run
```bash
pip install numpy pandas scipy scikit-learn pytest
python -m pytest -q tests
python -I src/lab.py .
```
Runtime is about 30 seconds. Data: Football-Data.co.uk (attribution required; files are not redistributed beyond this private project).

## In this repository
Raw CSVs are not committed. To rerun, put the 84 files listed in `data/MANIFEST.csv` into
`research/blacksmith/data/raw/` (`quant90 fetch` downloads the top-5 leagues; the Greek G1 files
come from the same site), then `python -I research/blacksmith/src/lab.py research/blacksmith`.
The checksums must match or the lab refuses to run.

Source status (2026-12-09): YouTube transcripts were read for four videos. Instagram (login
required), Telegram web preview (disabled by the channel) and telemetr.io (Cloudflare challenge)
could not be read, so claims made only there are absent. No betting-splits data was available,
so splits-based claims are marked untestable rather than estimated.
