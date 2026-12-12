# 30 Bridge, automation, backup (Phase 2)

Status classes: **T** implemented and tested, **U** implemented but untested, **P** partial, **B** blocked, **N** not implemented.

## Design
Engine (Python) stays system of record for research generation, release timing (hash-chained `publish_due`) and settlement determination from stored provider results.
Website (Base44) owns review/approval/scheduling UI, the public Results page and a cross-checked ledger that recomputes every P/L in decimal and rejects mismatches.
Protocol: signed POST (`x-q90-timestamp`, `x-q90-signature` = HMAC-SHA256(secret, ts.body), 300 s replay window), actions `upsert_research, pull_decisions, mark_published, settlements, heartbeat, health, export_page`, all idempotent.

## Feature status
| Feature | Class | Evidence |
|---|---|---|
| Signed bridge protocol, replay/tamper rejection, retries with backoff | T | tests/test_bridge_e2e.py (real Base44 JS code in a Node test double) |
| Research push, admin decision pull, engine-side release, mark published | T | same |
| Auto-settlement push: win/loss/push/half-win/parlay won/lost; evidence+provider+retrieved_at stored | T | same |
| Cross-language P/L reconciliation, ROI/units summary, demo kept out of real net | T | same |
| Repeat processing creates no duplicate settlements/audit rows, even when acks are lost | T | same |
| Website unreachable: failure reported, nothing changes, recovers next run | T | same |
| Engine compliance gate overrides a website approval | T | same |
| Backup export, independent verification, tamper detection, isolated SQLite restore, Fernet-encrypted memberships | T | same |
| Workflow files bridge.yml / bridge-backup.yml | U | YAML parses; never run on GitHub (needs secrets) |
| Deployed Base44 route reachability, `request.clone()` behaviour, secrets | U/B | needs private deployment (founder approval) and BRIDGE_SECRET |
| Base44 own scheduler (workflows) | N | step syntax unverified; GitHub Actions cron used instead |
| Postponed/no-result events never settled | T | test_pending_event_is_not_settled_and_postponed |
| Half results on parlays, corrected/conflicting provider results | P | engine routes to manual review (existing rules); not exercised via bridge |
| New results providers, experiments scheduler, event-matching library | N | not done this session |
| Desktop/tablet/mobile screenshots of the Base44 site | B | preview is login-gated for the agent |
| Payments | off by design | |

## Limits to know
- The test double proves protocol and ledger logic, not Base44 hosting.
- Actions cron can lag several minutes; scheduled release = scheduled time + lag.
- Engine DB sits in the Actions cache (evictable). The website holds a second copy of publications/settlements; a durable Postgres is recommended (founder decision).

## Founder actions
1. Approve a Private deployment of the Base44 app (only so `/api/public-routes/bridge` becomes reachable). Not done.
2. Generate a random secret yourself; set `BRIDGE_SECRET` in the Base44 app secrets and as GitHub Actions secret, plus `BRIDGE_URL` (deployed route URL). Optional `BACKUP_KEY` (Fernet key: `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`). The agent cannot set GitHub secrets (blocked) and secrets must not be pasted in chat.
3. Decide durable database (Neon/Supabase free tiers; no purchase made).
4. Upload the Blacksmith transcripts for BS-003/BS-012.

## Recovery
Latest file in branch `ledger-backups/files/` (decrypt with BACKUP_KEY if `.enc`); `quant90.bridge.backup.verify_export` then `restore_to_sqlite` rebuilds a database; re-import to the app is manual (no import action exists yet).

## Operating cost
$0 (GitHub Actions on a private repo uses the free minutes: 15-min job ~ 2,900 runs/month, each short; monitor usage). Base44 plan costs are the founder's existing plan.

## Phase 3 (2026-12-12): private deployment and durable database
- Base44 app set to **private_with_login** (verified in the app record) and deployed from checkpoint 6b1d37cec28e42f9c52fa371. App URL: https://quant90-20e6ce25.base44.app . Bridge URL: https://quant90-20e6ce25.base44.app/api/public-routes/bridge . BRIDGE_SECRET set in the app (value supplied by the founder in chat: treat as exposed, rotate before real use).
- Reachability from the agent session: **not tested**; the session's network policy denied the host. Environment `quant90-beta` created (personal, exact hosts incl. the app host); a new thread on it is needed.
- Database: PostgreSQL via `DATABASE_URL` (Neon Free, limits checked 2026-12-12 on neon.com/docs/introduction/free-plan: 1 GB storage/project, 100 CU-hours/month, scale to zero after 5 min, 6 h history, 10 branches). A 15-minute job wakes the database each run; estimated ~70 CU-hours/month at 0.25 CU (tight) so the interval may need to become 30 minutes.
- `quant90 db-migrate --to <url>` copies every table exactly, refuses a non-empty target, re-walks hash chains. `quant90 db-backup` writes a verified logical backup (encrypted; refuses without BACKUP_KEY).
- Tested locally on SQLite and on a local PostgreSQL 16 server (not Neon): migration, append-only triggers, backup/restore, tamper detection, full bridge lifecycle (tests/test_portable_db.py, tests/test_bridge_e2e.py with Q90_TEST_PG).
- Workflows no longer use the Actions cache for the database (collect.yml keeps the cache only for re-downloadable raw files).
