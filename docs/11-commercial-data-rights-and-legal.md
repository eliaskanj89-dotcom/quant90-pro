# 11. Commercial data rights and legal notes

Status: working research notes, **not legal advice**. Nothing here has been reviewed by a lawyer. Paid betting-related content stays disabled (`paid_content_enabled=false`) and payments stay off (`payments_enabled=false`) until the items under "Gate before launch" are done.

Rule used throughout: an open-source *code* licence says nothing about the *data* the code fetches. Rights come from the data owner's terms.

## Per-source rights (what we know, and what we do not)

| Source | Used for | Commercial use / redistribution | Verdict for a paid site |
|---|---|---|---|
| StatsBomb open data | event data research | Research use only, no redistribution, credit and logo required | **Do not use in paid content.** Research tab only, never shown to members |
| Tennis Match Charting Project | tennis research | CC BY-NC-SA (non-commercial) | **Do not use in paid content** |
| Football-Data.co.uk | results, historical odds | Site states no licence or commercial terms | **Unclear. Ask the owner in writing** before showing any of it on a paid site. Until then use for private research only |
| ClubElo | Elo ratings | Terms not confirmed by us | **Unclear. Ask**; also the API times out from our runners |
| The Odds API | observed prices | UI/website display including commercial use allowed; no resale or repackaging as a standalone data product; data must not be the main product sold | Allowed with care: show prices only as context beside research, keep attribution, never export bulk odds to members. Needs the free key from Elias and a re-read of terms at launch |
| nflverse (schedules, lines) | NFL | CC BY | Allowed with attribution. Betting lines inside it have an unverified upstream origin, so keep them as research context |
| F1DB, FiveThirtyEight Elo | F1, NBA | CC BY | Allowed with attribution |
| openfootball, martj42, Lichess | football, internationals, chess | CC0 | Allowed |
| Cricsheet | cricket | ODbL (share-alike on derived databases) | Allowed only if we can comply with share-alike; legal question for any published derived database |
| Retrosheet | MLB | Notice-based, attribution text required | Allowed with the required notice |
| Jolpica / OpenF1 | F1 | Terms not reviewed | Review before display |
| ESPN-derived packages | various | Upstream ESPN terms not cleared | **Do not use in paid content** |
| Sportradar, Sportmonks | future | Commercial licences, quote or price needed | Elias is sending the Sportradar inquiry; no purchase without approval |

Consequence today: the only data that is both verified-open and useful for a launch is nflverse, F1DB, FiveThirtyEight, openfootball, martj42, Lichess, Retrosheet, and The Odds API for display. Football (the main product) currently depends on Football-Data.co.uk, whose rights are unclear. **Football paid content is blocked on a written reply from that site or a licensed feed.**

## What the product itself already does
- Public pages carry attribution and a methodology page; the NOTICE file lists upstream credits.
- No raw third-party data is committed or exported in bulk; members see event-level facts and our own research text.
- Demo content is labelled and excluded from the public record.

## Regulatory areas to review (unresolved)
- **Tipster / betting-advice rules.** In the UK, ASA/CAP rules on betting tipsters and the Gambling Commission's advertising rules apply; other countries differ. Selling picks may need a licence or specific disclosures in some places. Unreviewed.
- **Age and geography.** The site enforces a minimum age (default 18, admin-configurable) by self-declared date of birth, and a blocked-country list (default empty). Self-declaration is weak; real age verification and the list of eligible countries are a legal decision.
- **Payment processors.** Stripe and others restrict or classify gambling-related and tipster services. Check Stripe's restricted-businesses list and get written confirmation before enabling live payments.
- **Advertising claims.** The site makes no profit claim. The tracker only allows an "edge" statement after 300+ settled selections with an interval above zero, and even then says independent validation is still required. Our own backtests showed the closing market beating our models.
- **Consumer, tax and privacy law.** VAT/sales tax on digital subscriptions, GDPR-style privacy duties, and the business's own jurisdiction (Elias is in Lebanon) need advice. Terms and Privacy pages are drafts, marked as such on the page.
- **Responsible gambling.** A dedicated page, a helpline note and 18+ messaging exist; the correct helpline per country is not yet localised.

## Gate before launch (all must be done)
1. Written permission or licensed replacement for Football-Data.co.uk and ClubElo data, or exclude them from member views.
2. Lawyer review of Terms, Privacy, tipster/advertising rules and eligible countries.
3. Processor confirmation for the business type; Stripe test-mode run end to end.
4. Age-verification method chosen; helpline text localised.
5. Elias's explicit approval to set `payments_enabled` and `paid_content_enabled`.
