# 12. Commercial website: install, deploy, security results, costs, limitations

## What was built (all in this repo)
- **Backend:** FastAPI (`src/quant90/api`) over the existing Python database. Argon2id passwords, signed session cookie, roles, server-side VIP checks on every request, rate limits, CSRF header, security headers, audit log.
- **Frontend:** React + TypeScript + Vite + Tailwind + Radix + TanStack Table + ECharts (`web/`). Public site, member dashboard (Today, Picks, Parlays, Results, Account), admin workspace. Light and dark modes, mobile bottom navigation.
- **Publication workflow:** draft, review, approve, schedule, publish, with automatic compliance checks (no promise wording, sources, observed odds with timestamp, uncertainty for any model number, parlay legs on different events).
- **Permanent record:** published picks and settlements are append-only (database triggers), hash-chained, with corrections as new rows plus audit entries. The tracker includes losses, drawdown, per-sport and per-market splits, closing-line comparison where closing prices exist, and a bootstrap interval from 30 settled selections.
- **Payments:** Stripe Checkout and signed-webhook handlers exist but are **inactive**.
- Existing Streamlit dashboard, MCP server, collectors and Blacksmith lab are unchanged.

## Install (local)
```bash
pip install -e ".[dev,mcp,dashboard,web,payments]"
cd web && npm ci && npm run build && cd ..
export QUANT90_DB_URL=sqlite:///data/quant90.sqlite
quant90 create-admin you@yourdomain.com        # prompts for a password
quant90 seed-demo                                # optional: labelled demo members and picks
QUANT90_DEMO_MODE=1 quant90 serve                # http://127.0.0.1:8000
```
Frontend development: `cd web && npm run dev` (proxies `/api` to port 8000). Checks: `npm run typecheck && npm test`, and `pytest`.

## Deploy
1. One small server or PaaS container running `uvicorn quant90.api.app:create_app --factory`, with `web/dist` built into the image. Use Postgres in production (`QUANT90_DB_URL=postgresql+psycopg://...`; the schema and triggers support it, but only SQLite has been run in tests).
2. Required environment: `QUANT90_ENV=production`, `QUANT90_JWT_SECRET` (32+ random characters), `QUANT90_TRUST_PROXY=1` behind a proxy. HTTPS is required (cookies become Secure, HSTS is sent, API docs are disabled).
3. Rate limiting is in memory, so run one instance, or move it to Redis before scaling out.
4. Never set `QUANT90_DEMO_MODE` in production.
5. Run `quant90 publish-due` on a schedule, or rely on the lazy tick in public requests.

## Payments: activation steps (not done, needs your approval)
Create a Stripe account in test mode, add a recurring price, put its id in Admin > Pricing, set `STRIPE_SECRET_KEY` (test key) and `STRIPE_WEBHOOK_SECRET` in the host's secrets, point the webhook at `/api/billing/webhook`, then switch `payments_enabled` on. Live keys are refused unless `QUANT90_ALLOW_LIVE_PAYMENTS=1`. Do not do this before `docs/11` gates are cleared.

## Test results
- Python: full suite passes (`pytest`), including 17 web tests. Frontend: typecheck, production build and 4 vitest tests pass.
- Security behaviours verified by automated tests: registration age/country/password rules; generic login errors and 5-failure lockout; login rate limit; CSRF header required; security headers; anonymous gets 401 and free members 403 on **every** `/api/admin` route (enumerated from the OpenAPI schema); VIP picks returned as locked stubs with no text for non-VIP; VIP detail and analysis endpoints refuse non-VIP; expired VIP loses access on the next request; Stripe-managed VIP without a period end gets no access; disabled users and password changes revoke sessions; hash-chain tamper detection; UPDATE/DELETE blocked on published picks, settlements and audit log; Stripe webhook signature check; live Stripe keys refused.
- **Not tested:** a real Stripe checkout or webhook from Stripe, Postgres, load, a third-party penetration test, accessibility audit, email delivery (no mail sender is connected, so notifications queue as `pending_no_sender`).
- Visual QA: desktop and mobile screenshots of public pages, free member, VIP member and admin in `/mnt/project-files/quant90/screenshots/`. Pages were checked in light mode; dark mode on a few. Some 401 lines in the browser console are the expected anonymous "who am I" call.

## Verified operating costs
- Research infrastructure: still **$0** (GitHub Actions, free data, local SQLite).
- Unavoidable if launched commercially (not purchased, no quotes obtained): web hosting, a domain, a transactional email provider, Stripe fees (published as about 2.9% + 30 cents per card charge, to be confirmed), legal review, possible data licences (Sportradar quote pending). No figure here is a verified quote.

## Remaining limitations
- Age check is self-declared; no identity verification.
- Terms and Privacy are drafts.
- Football data rights unresolved (docs/11).
- No profitable edge is claimed or demonstrated: the closing market beat our models in tests, so published selections are research, and the demo record is illustrative only.
- In-memory rate limiter; one instance only.
- Admin "reject" uses a browser prompt for the reason; no MFA for admins yet; password reset by email is not built (needs a mail sender).
- The preview runs only inside this session's container; there is no public URL.
