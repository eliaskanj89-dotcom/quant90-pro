# 31 Technical resources evaluation (2026-12-12)
Status key: **V** verified this session (page read; note some fetches returned a stored copy, dates given), **P** from earlier verified project docs (07, 11), **U** unverified recommendation. No purchases. Rights column is about commercial display, not research.

| Need | Candidate | Cost | Licence / rights | Reliability, maintenance, fit | Status |
|---|---|---|---|---|---|
| Durable DB | Neon Postgres Free | $0 | service terms | 1 GB, 100 CU-h/month, sleeps after 5 min, 6 h history only (so own backups needed); SQLAlchemy+psycopg works (tested on local PG16, not Neon) | V (neon.com/docs/introduction/free-plan, 2026-12-12) |
| Durable DB alt | Supabase Free | $0 | | no backups, pauses after a week idle (earlier note) | P |
| Scheduler | GitHub Actions cron | $0 private-repo free minutes | | best effort, can lag/skip; concurrency groups; used now | V (in use) |
| Scheduler alt | Base44 workflows | plan-dependent | | scheduled triggers exist; step syntax to call app code unverified | U |
| Dead-man monitoring | healthchecks.io Hobbyist | $0 | | 20 checks, 100 log entries each; notification channels not listed on page; not integrated yet | V (stored copy 2026-12-11) |
| Fuzzy team-name matching | RapidFuzz | $0 | MIT | candidate generator only; matches must stay human-reviewed above/below a threshold; not integrated (engine has its own identity map + reconciliation log) | V (stored copy 2026-11-11) |
| Results: football | Football-Data.co.uk | $0 | rights unclear, written permission needed for paid content | works from runners; Pinnacle closing stops Jan 2026 | P |
| Results: football cups/UCL | openfootball | $0 | CC0 | community, updated irregularly | P |
| Results: internationals | martj42/international_results | $0 | CC0 | | P |
| Results: NFL | nflverse | $0 | CC BY | | P |
| Results: F1 | Jolpica (Ergast successor), F1DB | $0 | CC BY (F1DB) | page with offset, limit 100 | P |
| Results: MLB | Retrosheet | $0 | notice required | historical logs | P |
| Live odds | The Odds API free key | $0 | display ok, no resale | founder key not configured | P |
| Not usable | Sackmann tennis, TML, ESPN-derived, StatsBomb for paid use | | | see docs/11 | P |

Not done: reliability measurement of each provider over time (needs weeks of collector history), a second independent results source per sport for cross-verification, and integration of RapidFuzz or healthchecks.io. Candidates still to evaluate: Understat/FBref (terms likely prohibit scraping, so excluded unless permission), official league result feeds (licensed, not free).
