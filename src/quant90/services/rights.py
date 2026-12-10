"""Provider-rights registry. The single source of truth for what each dataset may be used for.

Status values: permitted | permitted_conditions | research_only | pending | restricted | unknown.
Only `permitted` and `permitted_conditions` may feed public or member-facing outputs. Anything not listed is `unknown`
and is blocked. A free download is NOT commercial permission; permissions are tracked separately for display,
redistribution, storage, model training and derived outputs. Not legal advice; see docs/11 and docs/16.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

COMMERCIAL_OK = {"permitted", "permitted_conditions"}


@dataclass(frozen=True)
class Rights:
    source_id: str
    name: str
    status: str
    licence: str
    attribution: str
    display: str       # may we show it (or facts from it) on a paid site
    redistribute: str  # raw bulk redistribution
    store_train: str   # local storage and model training
    note: str
    checked: str = "2026-12-10"


REGISTRY: dict[str, Rights] = {r.source_id: r for r in [
    Rights("nflverse", "nflverse (schedules, results, lines)", "permitted_conditions", "CC BY 4.0", "Credit nflverse",
           "yes with attribution", "yes with attribution (no bulk resale planned)", "yes",
           "Betting lines inside have an unverified upstream origin: keep as research context."),
    Rights("nflverse_team_stats", "nflverse team stats", "permitted_conditions", "CC BY 4.0", "Credit nflverse", "yes with attribution",
           "yes with attribution", "yes", ""),
    Rights("f1db", "F1DB", "permitted_conditions", "CC BY 4.0", "Credit F1DB (f1db.com)", "yes with attribution", "yes with attribution", "yes", ""),
    Rights("fivethirtyeight_nba", "FiveThirtyEight NBA Elo (frozen 2015)", "permitted_conditions", "CC BY 4.0", "Credit FiveThirtyEight",
           "yes with attribution", "yes with attribution", "yes", "Frozen in 2015: not a current data source."),
    Rights("openfootball_ucl", "openfootball Champions League", "permitted", "CC0 1.0", "none required", "yes", "yes", "yes", ""),
    Rights("openfootball_leagues", "openfootball league fixtures/results", "permitted", "CC0 1.0", "none required", "yes", "yes", "yes",
           "Results only; no odds."),
    Rights("intl_results", "International results (martj42)", "permitted", "CC0 1.0", "none required", "yes", "yes", "yes", ""),
    Rights("retrosheet", "Retrosheet", "permitted_conditions", "Notice-based", "Required Retrosheet notice must be shown",
           "yes with notice", "restricted by notice", "yes", ""),
    Rights("the_odds_api", "The Odds API", "permitted_conditions", "Commercial subscription terms", "not required",
           "yes (display)", "no (no resale as a data product)", "yes",
           "Needs an API key (account). Verify the plan tier before launch."),
    Rights("football_data_uk", "Football-Data.co.uk", "pending", "No stated licence", "credit the site", "unclear: ask in writing",
           "no", "research only until answered", "Permission request drafted in docs/16 (NOT SENT)."),
    Rights("clubelo", "ClubElo", "pending", "Terms not confirmed", "credit clubelo.com", "unclear: ask", "no", "research only",
           "Host unreachable from our infrastructure; own Elo is the replacement."),
    Rights("statsbomb_open", "StatsBomb open data", "research_only", "Public Data User Agreement", "credit and logo", "no (research only)",
           "no", "research only", "Needs a commercial licence for any paid use."),
    Rights("tennis_mcp", "Tennis Match Charting Project", "research_only", "CC BY-NC-SA 4.0", "credit", "no (non-commercial)", "no",
           "research only", "Share-alike and non-commercial."),
    Rights("sportmonks", "Sportmonks", "pending", "Commercial subscription", "per contract", "per contract", "per contract",
           "per contract", "Not configured; no purchase without approval."),
    Rights("sportradar_splits", "Sportradar splits", "pending", "Enterprise contract", "per contract", "per contract", "per contract",
           "per contract", "Founder is sending the inquiry."),
]}


def rights_for(source_id: str | None) -> Rights:
    if source_id and source_id in REGISTRY:
        return REGISTRY[source_id]
    return Rights(source_id or "?", source_id or "unknown", "unknown", "unknown", "", "no", "no", "no",
                  "Not in the rights registry: blocked until reviewed.")


def commercial_ok(source_id: str | None) -> bool:
    return rights_for(source_id).status in COMMERCIAL_OK


def matrix() -> list[dict]:
    return [asdict(r) for r in REGISTRY.values()]


def markdown_matrix() -> str:
    head = "| Source | Status | Licence | Attribution | Display | Redistribute | Store/train | Note |\n|---|---|---|---|---|---|---|---|\n"
    return head + "\n".join(f"| {r.name} | **{r.status}** | {r.licence} | {r.attribution} | {r.display} | {r.redistribute} | "
                            f"{r.store_train} | {r.note} |" for r in REGISTRY.values())
