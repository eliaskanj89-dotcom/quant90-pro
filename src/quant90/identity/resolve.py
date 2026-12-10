"""Entity resolution: map provider team names to stable internal teams.

Rules (deterministic, no fuzzy guessing):
1. Exact provider key already mapped -> reuse.
2. Normalised name (suffixes like ' FC', country tags removed) equals a known canonical name
   or a row in config/team_aliases.csv -> map with method 'alias_table'.
3. Otherwise create a new team and record method 'new'. For providers flagged `must_match`
   (e.g. a UCL club from a covered league country) the mapping is recorded as 'unresolved'
   with confidence 0 and surfaced in the identity report instead of being guessed.
"""
from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from quant90.storage.db import ProviderIdMap, Team

ALIAS_FILE = Path(__file__).resolve().parents[3] / "config" / "team_aliases.csv"
_SUFFIX = re.compile(r"\b(fc|cf|afc|sc|ac|ssc|as|ss|ogc|rc|sv|vfl|vfb|tsg|fsv|bsc|1\.)\b", re.I)


def normalise(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = re.sub(r"\([A-Z]{3}\)", "", s)  # openfootball country tags
    s = _SUFFIX.sub(" ", s.lower())
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def load_aliases(path: Path = ALIAS_FILE) -> dict[str, str]:
    """normalised alias -> canonical Football-Data.co.uk name."""
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out[normalise(row["alias"])] = row["canonical"]
    return out


class Resolver:
    def __init__(self, session: Session, aliases: dict[str, str] | None = None):
        self.s = session
        self.aliases = load_aliases() if aliases is None else aliases
        self.cache: dict[tuple[str, str], str] = {}
        self.report: list[dict] = []
        for m in session.execute(select(ProviderIdMap).where(ProviderIdMap.entity_type == "team")).scalars():
            self.cache[(m.provider, m.provider_key)] = m.internal_id
        self.canonical = {normalise(t.name): t.id for t in session.execute(select(Team)).scalars()}

    def lookup(self, provider: str, key: str) -> str | None:
        """Existing team id for a provider name, or None. Never creates a team (used for cross-source checks)."""
        if (provider, key) in self.cache:
            return self.cache[(provider, key)]
        norm = normalise(key)
        target = self.aliases.get(norm)
        return self.canonical.get(normalise(target)) if target else self.canonical.get(norm)

    def team(self, provider: str, key: str, country: str | None = None, must_match: bool = False) -> str:
        ck = (provider, key)
        if ck in self.cache:
            return self.cache[ck]
        norm = normalise(key)
        target = self.aliases.get(norm)
        team_id = self.canonical.get(normalise(target)) if target else self.canonical.get(norm)
        method, conf = ("alias_table" if target else "exact_normalised"), 1.0
        if team_id is None:
            t = Team(name=key if not target else target, country=country)
            self.s.add(t)
            self.s.flush()
            team_id = t.id
            self.canonical[normalise(t.name)] = team_id
            if target:
                # reviewed alias whose canonical team is outside Football-Data coverage
                method, conf = "alias_table_new", 1.0
            else:
                method, conf = ("unresolved", 0.0) if must_match else ("new", 1.0)
            if must_match and not target:
                self.report.append({"provider": provider, "name": key, "country": country,
                                    "action": "created separate team; add an alias to config/team_aliases.csv"})
        self.s.add(ProviderIdMap(entity_type="team", internal_id=team_id, provider=provider,
                                 provider_key=key, method=method, confidence=conf))
        self.cache[ck] = team_id
        return team_id
