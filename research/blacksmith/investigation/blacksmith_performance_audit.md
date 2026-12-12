# Blacksmith Bets: performance audit

Date of audit: 2026-12-12. Verdict: **the advertised performance cannot be verified, and the one independent record found is negative for MMA.** This does not show the method loses or wins.

## Advertised claims
| Claim | Where | Period | Verifiable? |
|---|---|---|---|
| "Tracked 22% ROI" | Telegram bio, read 2026-12-09 | unstated | No public ledger |
| Last month 48 W, 25 L, 14.9% ROI on free plays | YouTube rEK_oN3--dc, 0:15 (published 2026-11-12) | one month | No ledger |
| Profitable 3+ years, stats posted weekly | same video | 3+ years | Weekly stats not located in any readable source |
| "9/9" UFC cards | titles of UFC 302 and Lewis v Nascimento videos | single events | Not checked; 9 bets on one card is a small sample |
| Pro ROI "3-6%" | FslA4pT3Ars, 1:19 | | His own stated realistic range |

## Independent record found
MMA Prophecy channel page (read 2026-12-12 through a fetch tool): 32 graded picks, 50% hit rate, -7.0 units, ROI -21.8%, flat 1u stakes, 34 videos analysed. Moneyline 27 picks -9.0% ROI; props 9 priced picks -4.9u. Page says picks are graded "walk-forward"; CLV is mentioned but no CLV figures were visible. The page covers roughly three years of videos but the active period filter and the odds source were not shown.

## Reading it honestly
- **Sample size:** 32 bets. With an assumed per-bet standard deviation of about 1.3 units (our assumption, odds mix unknown) the 95% interval for ROI is roughly -66% to +23%. A true +22% ROI sits near the edge of that interval, so this record alone cannot reject the advertised figure. It is, however, not evidence for it.
- **Coverage mismatch:** the tracker covers MMA picks taken from videos. The 22% claim appears to cover all plays including football and Telegram posts, which the tracker did not see.
- **Odds and units:** the tracker uses flat 1u and unstated prices. The creator's own units and timestamps are unknown. A pick shared after the line moved would be graded differently.
- **Publication coverage:** the tracker only sees videos. Free and paid Telegram plays, which the monthly claim refers to, are unreadable.
- **Third-party provenance:** MMA Prophecy is a commercial site with its own incentives. Its method is not independently audited by us.

## Our own tests
Our football lab could only test Ben's general claims (see claim registry), not his bets. Market closing prices beat all our models on 2012-2025 data, consistent with the market being hard to beat; this is not a verdict on him.

## What would settle it
A complete time-stamped ledger (bet time, book, price, stake, result) covering free and paid plays, ideally with closing prices to compute closing-line value. Without it, treat 22% as an unverified marketing claim. We do not conclude the method is profitable.
