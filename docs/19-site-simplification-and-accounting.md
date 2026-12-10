# 19. Product scope correction: a five-section capper site

QUANT90's customer product is a membership **capper website** (the replacement for a Telegram channel), not a stats portal. Customer sections: **Today's plays, Parlays, Results, Membership, Account**. Legal/FAQ/How-we-count pages sit in the footer.

## What changed
- Customer routes: `/`, `/parlays`, `/results`, `/membership`, `/account` (sign in/up when logged out), `/plays/:id`. Old `/app/*` redirects home.
- Event centre, team pages, model record and forecast archive moved behind the admin login (`/events`, `/model-record`, `/forecast-archive`, admin sidebar). Their APIs and the research backend, collector, MCP server and Blacksmith lab are untouched.
- Published entries now carry hypothetical **units** (stake). The explanation is optional. Free/VIP visibility is enforced on the server (locked rows reveal sport, competition and time only).
- Settlement states: won, lost, void, push, half won, half lost, pending, postponed, partly settled (parlay), under review. Admin sees a manual-review queue and can settle or correct with a required reason; every correction is a new row plus an audit entry.
- Live payments remain disabled (`payments_enabled`, `paid_content_enabled` false).

## Settlement rules (automatic, from stored authorised results)
- Markets: moneyline (h2h, incl. draw where the sport has one), totals and spreads with quarter lines. Anything else, a missing score, an unlinked event, or no result 3+ days after the event date goes to **manual review**; nothing is guessed.
- Cancelled/abandoned event: void. Postponed: stays open and shows Postponed. Two-way sports (NFL, NBA, MLB, NHL): a tied moneyline is a push.
- Parlay: odds are the product of leg odds. A lost leg loses the parlay at once. Void/push legs drop out at 1.00; half results scale the leg. With unresolved legs and no loss it shows "partly settled n/m".

## Accounting conventions
- Profit per unit: win = odds-1, half won = (odds-1)/2, push/void = 0, half lost = -0.5, lost = -1; times the entry's units.
- Net units = sum of profit. Settled units = stakes of settled plays, voids excluded (pushes included). ROI = net / settled units.
- Win rate = (won + 0.5 half-won) / (won + lost + half-won + half-lost); pushes/voids excluded.
- Periods use event date (UTC); weeks start Monday; all-time, by sport, singles vs parlays.
- Cumulative units and max drawdown (peak-to-trough) are in publication order.
- No edge claim is allowed below 300 settled plays with an interval above zero (unchanged).

## Tests
`tests/test_settlement_rules.py` (10) and `tests/test_performance.py` (6) plus the existing web, ledger and settlement tests. Database upgrade: new `research_entry.units` column is added automatically by `init_db`.
