# data/

Local data only. Everything in this folder except this README is git-ignored, because the
licences of Football-Data.co.uk and StatsBomb do not allow redistribution.

```
data/
  quant90.sqlite                      # default database (QUANT90_DB_URL overrides)
  raw/football_data_uk/*.csv          # one file per division and season, e.g. E0_2324.csv
  raw/football_data_uk/MANIFEST.csv   # file, source_url, sha256, bytes, verified_against_source_at
  raw/openfootball/champions-league/  # git clone (CC0)
  raw/statsbomb/open-data/            # sparse git clone: competitions, matches, lineups
```

`quant90 fetch` fills `raw/`. `quant90 ingest` loads it. A file whose SHA-256 differs from the
manifest is rejected and reported, never loaded.
