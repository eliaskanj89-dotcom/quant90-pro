# 25. Security report (2026-12-10)

Scope: the FastAPI backend, React frontend and repository. **No external penetration test was performed.** Findings come from automated tests, dependency audits and code review by the author, so independent review is still advised before launch.

| Area | Result | Evidence |
|---|---|---|
| Passwords | argon2id; generic login errors; lockout after repeated failures | `test_web.py` (lockout, generic errors) |
| Sessions | HTTP-only JWT cookies; password change revokes other sessions; disabled users rejected | `test_web.py` |
| CSRF | custom header required on state-changing calls; login rate limit | `test_web.py` |
| Authorization | every admin route rejects anonymous and member users (checked against the OpenAPI route list, so new routes are covered automatically) | `test_every_admin_route_rejects_anonymous_and_members` |
| VIP gating | restricted entries are never sent to unauthorised clients, including in CSV export | `test_vip_gating_is_server_side`, `test_security_extra.py`, `test_spec_features.py` |
| SQL injection | queries use bound parameters; injection-shaped input returned empty results and left the tables intact | `test_security_extra.py` |
| XSS | React escapes output; API returns JSON; security headers and a CSP restrict scripts to self | `test_security_headers` |
| CSV injection | cells starting with `=`, `+`, `-`, `@` are neutralised | `test_csv_export...` |
| Input validation | pydantic models, range and basis whitelists, unit limits | tests above |
| Secrets | none in source or the built bundle (scanned); keys come from environment variables; live Stripe keys refused unless explicitly allowed | `test_no_secrets_or_keys...`, `test_live_stripe_keys_refused` |
| Dependencies | `npm audit` (production): 0 vulnerabilities. `pip-audit` on the main runtime packages: none known | run 2026-12-10 |
| Ledger integrity | append-only triggers; hash chains verified; tampering detected | `test_ledger.py`, `test_chain_detects_tampering`, backup chain check |
| Rate limiting | in-memory limiter: **per-process only**; needs a shared store if run on several workers | known limitation |
| Database permissions | single application role; no least-privilege split yet | known limitation |
| Admin MFA | not implemented | known limitation |
| Error handling | API returns plain messages; no stack traces in responses | review only |

Open items before launch: independent review, MFA for admins, shared rate-limit store, least-privilege database roles, a log scrubber check, and a dependency-update routine (Dependabot is free).
