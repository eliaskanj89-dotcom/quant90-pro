# QUANT90 master specification and implementation tracker (canonical)

**Vision (unchanged):** QUANT90 is a simple, professional capper membership website supported by sophisticated private research, automated settlement and transparent historical performance accounting. It is not a live-score site, sportsbook, exchange, public stats database or wagering service. Paper research only: no wagers, no customer funds, live payments disabled.

**Authority:** the founder's master specification of 2026-12-10 (sections 1-36). This file is the single tracker; read it first when resuming. Last updated 2026-12-10 for the commit that contains it (see `git log -1`).

## Architecture
```
 public site (React)  ->  FastAPI  ->  publication ledger (append-only, hash-chained)
  Home, Plays, Parlays,      |            ^         settlement ledger (append-only)
  Results, Membership,       |            |
  Account, About...          |       rights gate  <- provider-rights registry (services/rights.py)
                             |            ^
 admin workspace (/admin) ---+--> publishing workflow (draft .. approved .. scheduled .. published)
  queue, review, disputes,   |            ^
  customers, pricing         |       settlement engine (services/publishing.py, core/settlement.py)
                             |            ^  authorised results (sport_event, source-tagged)
 private research (CLI, collector every 6 h, MCP server)
  Q90 Quant | Fundamentals | Market | Behavioral | Risk | Verification   (quant90.departments)
  prospective forecast archive, backtests, Blacksmith lab, backups (quant90 backup ...)
```

## Phase status
| Phase | Status | Evidence |
|---|---|---|
| A Audit and reconcile docs | **done (this pass)** | this file, docs 19-27; audit below |
| B Simplified public site | **done** | homepage, plays feed with filters, parlays, results, membership, account, About/Methodology/FAQ/Contact; graphite theme; screenshots |
| C Research consolidation, registries | **done at registry level** | departments module + test, literature (7 verified, rest pending), hypothesis registry, rights and coverage matrix |
| D Durable storage and backups | **partly done** | migrations, SQLite backup/verify/restore/recovery tests done; **no durable Postgres chosen or connected** |
| E Publication management and access | **done** | lifecycle states, rights gate, server-side gating |
| F Settlement and unit accounting | **done for moneyline/total/spread** | evidence, disputes, conflicts, idempotency, Decimal accounting |
| G Results archive | **done** | ranges, filters, free vs VIP, CSV, search |
| H Admin workspace | **partly done** | queue, lifecycle, rights, review, disputes, corrections exist; no job-status/backup-status/error-log panels |
| I Security and tests | **partly done** | doc 25; no external pen test, no admin MFA |
| J Private beta readiness | see doc 27 | |

## Audit: documentation vs actual behaviour (Phase A)
- Docs 12 and 13 describe the earlier public event centre, team pages and "Track record"/"Research" pages. Those are no longer customer routes (see doc 19); they remain admin-only. Docs 12/13 are history, not current behaviour.
- `docs/11` rights table is now enforced in code (`services/rights.py`); previously it was documentation only.
- Dead code: `web/src/pages/public.tsx` (old Home, Pricing, Methodology, About) and `member.tsx` list pages are unreachable. Remove in a cleanup commit. `views.tsx` `TrackerView` is still used by admin.
- Known inconsistencies: the Windows scripts are untested on Windows; the collector database lives in the Actions cache; football-data.org and Dixon-Coles results depend on sources whose commercial rights are pending.
- No duplicated settlement logic remains: parlay and single settlement share `evaluate_pick`.

## Tests (2026-12-10)
Python: 146 passed, 15 skipped (Streamlit dashboard tests that need an optional package). Web: 8 vitest tests, TypeScript check and production build pass. Run: `PYTHONPATH=src python -m pytest -q` and `cd web && npm test && npm run build`. CI result for the latest commit is recorded in the final report.

## Pending (priority order)
1. Choose and connect a durable database; schedule `publish-due`, `backup` and `recovery-test` against it.
2. Admin panels for job status, backup status and error logs; alerting.
3. Verify the remaining literature (Wunderlich and Memmert, Hegarty and Whelan, favourite-longshot, multiple testing) and extract findings from full texts.
4. Send permission requests (doc 16) after the founder approves; replace Football-Data with licensed data or keep football out of paid tiers.
5. Settlement for more markets (BTTS, props, tennis, F1) and a live results source with an outage/backoff wrapper.
6. Odds-range breakdown, admin MFA, shared rate-limit store, least-privilege DB roles.
7. Independent timestamping (not claimed today: the chain is tamper-evident, not independently verified).

## Blockers needing the founder
Durable database choice and any spend; legal review; data permissions; payment provider (founder's own task); `THE_ODDS_API_KEY`; Sportradar inquiry.

## Exact next action
Choose the durable Postgres host (doc 20), set `QUANT90_DB_URL` as a secret, then add the scheduled `publish-due` and backup jobs.


## 2026-12-12 Ultimate Master Prompt delta
- Done: Blacksmith investigation (docs: research/blacksmith/investigation/, commit 24be931); BS-001..020 registry (docs/28 + CSV); DOI verification pass (docs/21, 2 of 7 verified); VSiN rights note (docs/24).
- Open: design swap to obsidian #101113 / lime #D3FF74 / IBM Plex Mono + QUANT90 wordmark and screenshots; draw-band pre-registered test (BS-012); more transcripts (founder-supplied ones not seen by this thread); literature for Goto/Yamada, Simon, Baker/McHale, Cortis; settlement/automation panels per earlier open list; durable Postgres decision.

## Delta 2026-12-12 Phase 2 (see docs/30)
Bridge, scheduled workflows, backup/restore and E2E tests added. Tested: protocol, lifecycle, settlement, idempotency, backup. Untested: deployed route, GitHub runs. Blocked: deployment approval, secrets, screenshots.
