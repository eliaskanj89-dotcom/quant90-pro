# 17. Payments readiness (Stripe test mode only) and Lebanon

**Live payments stay OFF.** `payments_enabled` and `paid_content_enabled` are false. Live keys are refused unless `QUANT90_ALLOW_LIVE_PAYMENTS=1`.

## Test-mode setup (needs Elias; no charges)
1. Create a Stripe account in test mode (sandbox). No business verification is needed for test mode.
2. Create a recurring Price (test) and put its id in Admin > Plans.
3. Set `STRIPE_SECRET_KEY` (must start `sk_test_`) and `STRIPE_WEBHOOK_SECRET` as environment variables or `.env`. Never paste them in chat or commit them.
4. Webhook endpoint: `/api/billing/webhook` (use Stripe CLI `stripe listen --forward-to localhost:8000/api/billing/webhook`).
5. Use Stripe's published test card numbers only.
**Not tested:** real Stripe round trip. The code was written against Stripe's documented API and unit-tested with stubs.

## Eligibility findings (read 2026-12-10, verify before relying)
- Stripe's supported-countries list does not include Lebanon. The only Middle East country listed is the UAE.
- Stripe Atlas forms a Delaware LLC or C-corp for founders "from anywhere". Eligibility of Lebanese residents, banking, and fees were NOT verified.
- Stripe prohibits "sports forecasting or odds-making with a monetary or material prize". A subscription for analysis without prizes is not obviously covered, but sports predictions are a restricted-category risk. Get written confirmation from Stripe support before launch.
- Paddle prohibits the same prize category and reserves judgment. Lemon Squeezy lists gambling as regulated and says to contact support. Merchant-of-record services would shift VAT handling but still need approval of the business type.
- Lebanon local registration (IDAL page): 10-15 days. Forms: SAL, SARL, holding, offshore, branch. Needs a bank account with capital deposited, articles of association, minutes, registration request, commercial circular, domiciliation proof. Trade licence, tax and social-security steps were not read.

## Options
1. Lebanese SARL: slow, and no Stripe support for Lebanon.
2. Delaware LLC via Atlas or similar: possible route, confirm eligibility, costs, tax, and processor approval first.
3. Merchant of record (Paddle/Lemon Squeezy): ask whether predictions content is accepted.
4. Launch free tier only until 1-3 are settled (recommended).

A lawyer and accountant must confirm the choice. This is research, not legal or tax advice.
