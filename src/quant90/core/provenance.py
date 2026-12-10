"""Provenance and freshness for every observation, and the standard tool envelope."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Freshness(str, Enum):
    LIVE = "live"
    DELAYED = "delayed"
    STALE = "stale"
    HISTORICAL = "historical"  # a settled historical record; never presented as live
    UNKNOWN = "unknown"
    MISSING = "missing"


class SourceRef(BaseModel):
    provider: str
    record_id: str | None = None
    url: str | None = None
    retrieved_at: datetime | None = None
    observed_at: datetime | None = None
    sha256: str | None = None
    licence: str | None = None


class ValidationResult(BaseModel):
    status: str = "ok"  # ok | warn | fail
    checks: list[dict[str, Any]] = Field(default_factory=list)

    def add(self, name: str, passed: bool, detail: str = "", critical: bool = False) -> None:
        self.checks.append({"check": name, "passed": passed, "detail": detail, "critical": critical})
        if not passed:
            if critical:
                self.status = "fail"
            elif self.status == "ok":
                self.status = "warn"


class Envelope(BaseModel):
    """Standard response for MCP tools and the API: data plus where it came from."""
    data: Any = None
    sources: list[SourceRef] = Field(default_factory=list)
    validation: ValidationResult = Field(default_factory=ValidationResult)
    errors: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=utcnow)
    is_demo: bool = False
    mode: str = "research_paper_testing_only"

    def to_json(self) -> str:
        return self.model_dump_json(indent=2)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canonical_hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
