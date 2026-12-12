# 29. Base44 customer app (QUANT90)

App id `6b1d3163e790c4cf20e6ce25` (TanStack Start, JavaScript). Checkpoint `6b1d338eec62b7e8fb02b74b` (Base44 git 42516e1). Created 2026-12-12. Editor: https://app.base44.com/apps/6b1d3163e790c4cf20e6ce25/editor/preview

## Architecture
- Base44 hosts the public site, accounts (platform login), entities (Pick, Settlement, Membership, AuditLog, Setting) and server functions. All entities are admin-only through row-level rules; public pages read only through server functions using the service role, which strip VIP fields for non-members.
- The Python research engine (this repo) stays the private research backend. It is NOT connected to the Base44 app yet. Planned link: an exported, human-reviewed file or a signed endpoint feeding the review queue. Nothing is published automatically.
- Accounting is decimal-safe (BigInt, 1e-4) in `src/lib/accounting.js` with independent hand-computed tests (`scripts/accounting.test.mjs`, passing).

## What works (verified by build, lint and unit test only)
lint clean, `vite build` ok, accounting tests pass, all routes serve (200; unknown info slug 404).

## Not verified end to end
Preview requires a Base44 login, so VIP gating, publishing workflow, settlement idempotency and admin permissions have not been exercised against live entities. Treat as untested until the founder or a follow-up session runs them in the preview with demonstration data.

## Known gaps
No automatic result retrieval; settlement is manual with evidence. Scheduled release runs on page load, not a timed job. No independent backup of Base44 data. Notifications queued only. Payments disabled in code. Python engine not wired. No screenshots yet (preview is login-gated for the agent). Brand assets limited to an inline SVG mark.
