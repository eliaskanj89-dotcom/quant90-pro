# 16. Commercial data-permission requests (DRAFTS - NOT SENT)

**Status: nothing in this file has been sent.** Each draft needs Elias's approval and his own sender address before use. Replace the bracketed fields. Do not attach data or credentials.

## Common description (reuse in every request)
QUANT90 is a subscription-based sports intelligence platform. It publishes our own statistics, model outputs, historical analysis and a public forecast archive. It does not resell, redistribute or offer bulk download of any provider's dataset, and it does not take wagers.

Questions we ask each provider:
1. May we use your data to compute derived statistics, ratings and model outputs that appear on a paid subscription site?
2. May we display historical results/analysis built from it, and which raw fields (if any) may be shown?
3. Is attribution required, and in what form?
4. What fee or licence applies, if any? We will not proceed without written confirmation.
5. Are there restrictions by country, by use in betting-related content, or on storing a local copy?

## A. Football-Data.co.uk (results and historical odds CSVs)
Subject: Commercial-use question - derived statistics from Football-Data.co.uk

Hello,
I run QUANT90 [URL], a subscription-based sports intelligence platform. We currently use your historical results and odds CSVs for research only. Before any paid launch we would like written permission, or your terms, for: (1) derived statistics, ratings and model outputs on a paid site; (2) displaying historical match results and odds-derived analysis; (3) no resale or bulk redistribution of your files. How should we credit you, and is a licence fee required? Until we hear from you we keep football content built on your data out of paid tiers.
Thank you, [Name], [contact]

## B. ClubElo
Subject: Commercial-use question - ClubElo ratings

Hello Lars,
QUANT90 is a subscription-based sports intelligence platform. We would like to know whether we may use ClubElo ratings (api.clubelo.com) in paid content: displaying ratings and rating-derived forecasts, with credit and a link, without redistributing the dataset. If not permitted we will use our own Elo implementation, which is already in place. [Name]
(Note: the terms page could not be read from our cloud environment; address the maintainer personally and check clubelo.com for current contact details. No data from ClubElo has been loaded because the host is unreachable from our infrastructure.)

## C. StatsBomb (open data)
Subject: Commercial licence question - StatsBomb open data

Hello,
We use StatsBomb Open Data for research and credit StatsBomb. QUANT90 is a subscription-based sports intelligence platform. May we use open-data-derived statistics and model outputs on a paid site, and show StatsBomb-credited charts, without redistributing the raw events? If the open licence is research-only, what commercial licence would be required and at what cost? Until answered, no StatsBomb-derived content appears in paid tiers.
[Name]

## D. Tennis providers
- Jeff Sackmann / Tennis Abstract (tennis_atp, tennis_wta): licence is CC BY-NC-SA 4.0 (non-commercial). Ask via GitHub issue or the contact on tennisabstract.com whether a commercial licence exists for derived ratings and model outputs.
- Tennis Charting Project (match-charting data): same request; check its stated licence first.
- Commercial alternatives (Sportradar tennis, Sportmonks) need a quote, which is a purchase: do not engage without approval.

Draft: "QUANT90 is a subscription-based sports intelligence platform. Your data is CC BY-NC-SA. Would you grant a separate commercial licence for derived ratings, model outputs and historical analysis, with credit, and no redistribution of the raw files? What terms apply?"

## E. The Odds API
Their terms (read 2026-12-10) allow commercial display, storage and model training, forbid reselling as a standalone data product, and do not require attribution. A confirmation email is optional. Draft: "QUANT90 will show odds-derived comparisons and our model outputs on a paid site, without reselling your feed or exposing raw bulk odds. Please confirm this is within your terms and which plan tier covers it." Free tier for testing only; no purchase without approval.

## F. Other restricted providers
- football-data.org: attribution required; data must not be referenced after cancelling; one key per app. Ask whether the free tier may support a commercial site.
- Sportradar (Elias sends the inquiry himself): ask for display rights, splits/trends licence, price.
- Sportmonks: request commercial terms for the Starter plan before any purchase.
- Jolpica/F1DB/OpenF1 (CC BY or open): keep attribution; confirm OpenF1 terms for commercial use.

## Free alternatives where rights are restricted
| Need | Alternative | Licence | Status |
|---|---|---|---|
| Football ratings | Our own Elo (`elo_history`) | ours | Done |
| Football fixtures/results | openfootball | CC0 | In use; covers top 5 leagues |
| NFL | nflverse | CC BY | In use |
| F1 | F1DB | CC BY | In use |
| MLB | Retrosheet | free with notice | In use |
| Tennis | none free for commercial use found | - | Open gap |
| Football odds | The Odds API (display OK) | commercial terms | Key pending |
