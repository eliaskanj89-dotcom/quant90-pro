# 27. Private beta and launch readiness (2026-12-10)

Definition of done is section 35 of the master specification. Status per item, stated plainly.

| Criterion | Status |
|---|---|
| Looks like a professional capper membership site | Yes in the local build (graphite theme, five sections, mobile tab bar). Not reviewed by anyone but the author |
| Unnecessary public dashboards removed | Yes (admin-only now) |
| Free and VIP access works | Yes, enforced server-side and tested |
| Approved entries publish and schedule | Yes |
| Original records preserved | Yes: append-only triggers, hash chain, tested; **independent timestamping does not exist** |
| Supported entries settle automatically | Yes for moneyline, totals and spreads from stored results. **No live results feed is wired**, so settlement depends on the collector having ingested the result |
| Unit calculations correct | Yes, Decimal accounting checked against hand calculations |
| Results consistent across pages | Yes, one tracker function feeds the site, admin and CSV |
| Ambiguous settlements go to manual review | Yes, including conflicts, missing scores, stale events, restated results (disputes) |
| Admin can operate efficiently | Partly: queue, review, disputes, corrections yes; no job, backup or error panels |
| Scheduled processes run reliably | **Not yet**: publish and settlement jobs are not scheduled; no durable database |
| Backups and recovery work | SQLite yes (tested); Postgres path documented only |
| Security tests pass | Automated checks pass; no external review, no admin MFA |
| Desktop and mobile work | Screenshots reviewed on both; no automated responsive tests beyond component tests |
| Research limits documented | Yes (docs 15, 21, 22) |
| Commercial restrictions enforced | Yes for events and listed sources. Entries that list no source and link no event are not blocked |
| Live payments disabled | Yes |

**Verdict:** technically close to a private beta *on a local or single-server SQLite deployment run by the founder*, with a manual settle step. It is **not** ready for a public or paid launch.

## Remaining limitations (honest list)
No proven edge: the bookmaker close beat our models. Football data rights pending. No live results feed, injuries or lineups. Durable database and hosting undecided. Windows scripts untested on Windows. Legal drafts unreviewed. Literature findings not yet extracted. Demo content is the only content in screenshots.

## Commercial launch checklist (separate milestone)
Data permissions or licensed replacements; lawyer review (doc 18); founder's payment provider and legal entity; durable hosting with backups; scheduled jobs and monitoring; independent security review; at least 300 real settled plays before any performance statement, with the prospective bar in doc 15 for any edge claim; privacy, terms, age and country policies approved; support address published.
