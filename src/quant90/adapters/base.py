"""Provider adapter interface.

Every adapter declares its source metadata (licence, terms status, whether it can provide live
data) and reports health honestly. Paid providers raise ProviderNotConfigured until a key is set
AND QUANT90_ALLOW_PAID_PROVIDERS=1 is set by the owner. Nothing here ever places a bet.
"""
from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from quant90.core.provenance import utcnow


class ProviderNotConfigured(RuntimeError):
    pass


class ProviderBlocked(RuntimeError):
    """The network or the provider refused access. Never substitute data when this happens."""


@dataclass
class SourceMeta:
    id: str
    name: str
    kind: str
    licence: str
    terms_status: str
    url: str | None
    live_capable: bool
    notes: str = ""
    latency: str = "historical"  # historical | scheduled | delayed | live  (what we actually deliver, not the provider's best)
    min_interval_minutes: int = 360  # never poll more often than this (provider limits and courtesy)
    cost: str = "$0"


@dataclass
class Health:
    source_id: str
    status: str  # ok | degraded | blocked | not_configured | untested
    checked_at: datetime = field(default_factory=utcnow)
    detail: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class Adapter(ABC):
    meta: SourceMeta

    @abstractmethod
    def health(self) -> Health: ...


class PaidProviderAdapter(Adapter):
    env_key: str = ""

    def _require(self) -> str:
        key = os.environ.get(self.env_key, "")
        if not key:
            raise ProviderNotConfigured(f"{self.meta.name}: {self.env_key} is not set (no subscription approved)")
        if os.environ.get("QUANT90_ALLOW_PAID_PROVIDERS") != "1":
            raise ProviderNotConfigured(f"{self.meta.name}: paid providers are disabled until the owner approves")
        return key

    def health(self) -> Health:
        try:
            self._require()
        except ProviderNotConfigured as exc:
            return Health(self.meta.id, "not_configured", detail=str(exc))
        return Health(self.meta.id, "untested", detail="key present; integration has not been tested against the live API")
