"""Betting-splits provider interface.

A split is the share of tickets (bets) and of money (handle) on each selection, as reported by a
licensed provider from named bookmakers. QUANT90 stores only what a provider delivered:

* ticket_pct and money_pct are percentages in [0, 100]; either may be None if not reported,
  but never both. Values are never estimated, interpolated or carried forward.
* captured_at must be a timezone-aware time stamp from the provider.
* originating_bookmakers and sample_note describe whose customers the numbers represent.

Interpretation limits (documented, enforced in reports): splits describe a subset of customers
of the named bookmakers. They do not identify professional bettors, and money percentage is not
evidence of 'sharp' activity.

No provider is configured. `SportradarSplits` (future_providers.py) is the planned
implementation; until then every competition-season is marked 'missing' in splits_coverage.
"""
from __future__ import annotations

from abc import abstractmethod
from datetime import datetime

from pydantic import BaseModel, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from quant90.core.provenance import utcnow
from quant90.core.settlement import MarketKey
from quant90.storage.db import Fixture, Season, SplitObservation, SplitsCoverage


class SplitRecord(BaseModel):
    fixture_id: str
    provider: str
    originating_bookmakers: str
    market_key: str
    selection: str
    line: float | None = None
    ticket_pct: float | None = None
    money_pct: float | None = None
    captured_at: datetime
    sample_note: str | None = None
    source_id: str

    @field_validator("ticket_pct", "money_pct")
    @classmethod
    def _pct(cls, v):
        if v is not None and not 0.0 <= v <= 100.0:
            raise ValueError("percentages must be within [0, 100]")
        return v

    @field_validator("captured_at")
    @classmethod
    def _tz(cls, v: datetime):
        if v.tzinfo is None:
            raise ValueError("captured_at must be timezone-aware")
        return v

    @field_validator("market_key")
    @classmethod
    def _market(cls, v):
        MarketKey.parse(v)
        return v

    @model_validator(mode="after")
    def _something_reported(self):
        if self.ticket_pct is None and self.money_pct is None:
            raise ValueError("a split needs ticket_pct or money_pct; missing data is recorded in splits_coverage instead")
        return self


class SplitsProvider:
    """Base class for a licensed splits provider."""
    provider_id: str = ""

    @abstractmethod
    def fetch(self, fixture_id: str) -> list[SplitRecord]:
        """Return the provider's records for one fixture, or [] when it has none. Never fabricate."""


def store_splits(session: Session, records: list[SplitRecord]) -> int:
    """Validate (pydantic already did), check that per-market percentages are consistent, then append."""
    groups: dict[tuple, list[SplitRecord]] = {}
    for r in records:
        groups.setdefault((r.fixture_id, r.provider, r.market_key, r.captured_at), []).append(r)
    for key, g in groups.items():
        for field in ("ticket_pct", "money_pct"):
            vals = [getattr(r, field) for r in g]
            if all(v is not None for v in vals) and len(vals) > 1 and abs(sum(vals) - 100.0) > 2.0:
                raise ValueError(f"{field} across selections of {key[2]} sums to {sum(vals):.1f}, not ~100")
    for r in records:
        session.add(SplitObservation(**r.model_dump()))
    session.flush()
    # coverage: competition-seasons with at least one observation become 'partial'
    now = utcnow()
    for fid in {r.fixture_id for r in records}:
        f = session.get(Fixture, fid)
        label = session.get(Season, f.season_id).label
        prov = records[0].provider
        cov = session.execute(select(SplitsCoverage).where(SplitsCoverage.provider == prov,
                                                           SplitsCoverage.competition_id == f.competition_id,
                                                           SplitsCoverage.season_label == label)).scalar()
        if cov is None:
            session.add(SplitsCoverage(provider=prov, competition_id=f.competition_id, season_label=label, status="partial",
                                       note="Observations stored from the provider.", checked_at=now))
        elif cov.status == "missing":
            cov.status, cov.note, cov.checked_at = "partial", "Observations stored from the provider.", now
    session.flush()
    return len(records)
