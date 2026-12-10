# 26. Automation schedule and operating costs

## Scheduled jobs
| Job | Where | When | Purpose | On failure |
|---|---|---|---|---|
| `ci` | GitHub Actions | every push | tests and build | red check; nothing deploys |
| `collect` | GitHub Actions (`collect.yml`) | every 6 h | fetch sources on their own minimum intervals, run prospective forecasts, print chain head | step fails visibly; sources keep per-source retry state; reruns are idempotent |
| `publish-due` + settlement | `quant90 publish-due` | **not scheduled yet** | publish approved scheduled entries, settle finished plays | needs the durable database first (Actions cache is not a safe home for the ledger) |
| `backup` / `recovery-test` | `quant90 backup`, `quant90 recovery-test` | **not scheduled yet** | consistent backup and restore proof | exit code is non-zero if verification fails |
| `paper-forecast` / `paper-evaluate` | inside `collect` | every 6 h | lock pre-event forecasts, score settled ones | idempotent |

Engineering already in place: per-source polling intervals, retry state, idempotent settlement (a database index allows one automatic settlement per play), structured JSON output. **Not yet built:** job locking across machines, exponential-backoff wrapper for the provider outage case, alerting. Notifications are queued but not delivered because no email provider is connected.

## Costs
| Item | Cost today | Note |
|---|---|---|
| Code, CI, collector | $0 | GitHub Actions allowance |
| Datasets | $0 | open or free sources |
| Models | $0 | deterministic Python, no paid AI calls in operation |
| Durable database | $0 on a free tier, but see doc 20 | paid tier probably needed for launch ($15 to $25/month range from the plan pages) |
| Web hosting | not chosen | needs a host for the API and site; a free tier may exist, unverified |
| The Odds API | free tier 500 credits/month | paid plans start higher; needs a key |
| Email provider | none connected | needed for notifications |
| Payments | $0 (disabled) | processor fees only after launch; the founder is choosing the provider |
| Legal review, data licences | unknown | unavoidable; separate from the $0 research goal |
Nothing has been purchased.
