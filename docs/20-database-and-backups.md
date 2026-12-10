# 20. Database, migrations and backups

## Where data lives today
- **Local development and preview:** SQLite (`data/quant90.sqlite` or `QUANT90_DB_URL`), WAL mode, foreign keys on.
- **Collector (GitHub Actions):** a SQLite file kept in the Actions cache. **The cache is not a permanent archive**: it can be evicted, so it must not hold the only copy of the publication ledger or prospective forecasts. Treat it as a scratch collector until a durable database exists.
- **Production:** not chosen. The code runs on SQLite and PostgreSQL (SQLAlchemy, append-only triggers for both).

## Durable PostgreSQL options (plan pages read 2026-12-10; the fetch tool returned stored copies, so recheck before deciding)
| | Supabase Free | Neon Free |
|---|---|---|
| Storage | 500 MB per project | 1 GB per project, 20 GB total; writes blocked over the limit |
| Compute | shared CPU, 500 MB RAM | 100 CU-hours per project per period; suspends after 5 minutes idle |
| Inactivity | projects paused after 1 week of inactivity | not paused for inactivity |
| Backups | not included on Free | 6-hour history window, 1 GB limit |
| Paid | Pro from $25/month, daily backups kept 7 days | pay-as-you-go, example about $15/month for a small database |
| Commercial use | not restricted on the page | not addressed on the page: confirm in the terms |

Reading: the ledger is small (tens of MB for years), so storage is not the constraint. The constraints are **no backups on Supabase Free, a pause policy, and Neon's short history window**. A free Postgres is acceptable for a private beta only if our own backups run off-platform. A paid tier is likely needed for launch; that is a decision for the founder and nothing has been bought.

## Migrations
`src/quant90/storage/migrate.py`: numbered idempotent steps recorded in `schema_migration`, run by `init_db` at start-up. `create_all` only makes new tables, so every change to an existing table is a step. Tested against a simulated first-release database. Before any production upgrade: `quant90 backup` first.

## Backups (SQLite today)
| Command | What it does |
|---|---|
| `quant90 backup [--dir data/backups]` | consistent copy via SQLite's online backup API, plus a manifest (SHA-256, size, row counts, ledger head) |
| `quant90 backup-verify FILE` | hash, SQLite integrity check, manifest counts, ledger head, and a full recomputation of the publication hash chain |
| `quant90 restore FILE --to PATH` | verifies first, restores to a **new** file, never overwrites |
| `quant90 recovery-test` | backup, verify, restore to scratch, compare counts |

Tested: backup and restore, restore refusing to overwrite, a tampered backup being rejected, migrations on an old database. For PostgreSQL, use the provider's backups or `pg_dump` scheduled off-platform; that path is documented, **not implemented or tested here**.

## Rules
No migration or restore touches production without a verified backup. Environment separation: `QUANT90_DB_URL` per environment; demo data only with `QUANT90_DEMO_MODE=1` and flagged `is_demo`. Foreign keys, unique constraints (one forecast per event and model, one automatic settlement per play) and append-only triggers are enforced by the database.
