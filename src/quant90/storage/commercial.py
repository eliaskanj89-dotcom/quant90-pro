"""Tables for the membership website: users, plans, subscriptions, research workflow, the permanent
published-selection record, settlements, audit log and notification outbox.

Append-only (UPDATE and DELETE blocked by database triggers): published_pick, pick_settlement, audit_log.
A correction to a settled record is a NEW pick_settlement row that supersedes the previous one, plus an
audit_log entry; nothing is edited or removed.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from quant90.storage.db import Base, new_id


class AppUser(Base):
    __tablename__ = "app_user"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(10), default="member")  # member | admin
    display_name: Mapped[str | None] = mapped_column(String(80))
    date_of_birth: Mapped[date] = mapped_column(Date)
    country: Mapped[str] = mapped_column(String(2))  # ISO 3166-1 alpha-2, self-declared
    age_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    terms_accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    notify_new_research: Mapped[bool] = mapped_column(Boolean, default=False)
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    token_version: Mapped[int] = mapped_column(Integer, default=0)  # bump to revoke every session
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Plan(Base):
    __tablename__ = "plan"
    code: Mapped[str] = mapped_column(String(20), primary_key=True)  # free | vip
    name: Mapped[str] = mapped_column(String(40))
    price_cents: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    interval: Mapped[str] = mapped_column(String(10), default="month")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    provider_price_id: Mapped[str | None] = mapped_column(String(80))  # Stripe price id, set when payments are approved
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Subscription(Base):
    __tablename__ = "subscription"
    user_id: Mapped[str] = mapped_column(ForeignKey("app_user.id"), primary_key=True)
    plan_code: Mapped[str] = mapped_column(ForeignKey("plan.code"), default="free")
    status: Mapped[str] = mapped_column(String(12), default="none")  # none | trialing | active | past_due | canceled
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider: Mapped[str] = mapped_column(String(12), default="none")  # none | manual | stripe
    provider_customer_id: Mapped[str | None] = mapped_column(String(80))
    provider_subscription_id: Mapped[str | None] = mapped_column(String(80))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ResearchEntry(Base):
    """Editable workflow object. Becomes immutable only by being copied into published_pick on publication."""
    __tablename__ = "research_entry"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(10))  # pick | parlay | research
    title: Mapped[str] = mapped_column(String(160))
    event_id: Mapped[str | None] = mapped_column(ForeignKey("sport_event.id"), index=True)
    sport: Mapped[str] = mapped_column(String(30), index=True)
    competition: Mapped[str] = mapped_column(String(80), index=True)
    event_name: Mapped[str] = mapped_column(String(200))
    start_time: Mapped[str | None] = mapped_column(String(40))  # as published by the source, with zone
    market: Mapped[str | None] = mapped_column(String(20))  # h2h | total | spread | parlay
    selection: Mapped[str | None] = mapped_column(String(60))
    line: Mapped[float | None] = mapped_column(Float)
    units: Mapped[float] = mapped_column(Float, default=1.0)  # hypothetical stake in units
    observed_odds: Mapped[float | None] = mapped_column(Float)  # decimal, as observed (fact)
    odds_source: Mapped[str | None] = mapped_column(String(80))
    odds_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    model_prob: Mapped[float | None] = mapped_column(Float)  # model estimate (not a fact)
    prob_low: Mapped[float | None] = mapped_column(Float)
    prob_high: Mapped[float | None] = mapped_column(Float)
    model_name: Mapped[str | None] = mapped_column(String(60))
    model_version: Mapped[str | None] = mapped_column(String(40))
    rationale: Mapped[str] = mapped_column(Text, default="")
    stats: Mapped[list | None] = mapped_column(JSON)  # [{label, value, source}] observed statistics
    sources: Mapped[list | None] = mapped_column(JSON)
    legs: Mapped[list | None] = mapped_column(JSON)  # parlay legs: [{event_id, event_name, market, selection, line, odds}]
    tier: Mapped[str] = mapped_column(String(5), default="vip")  # free | vip
    status: Mapped[str] = mapped_column(String(12), default="draft")  # draft|in_review|approved|scheduled|published|rejected
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    validation_note: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("app_user.id"))
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("app_user.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    published_pick_id: Mapped[str | None] = mapped_column(String(32))


class ProspectiveForecast(Base):
    """A forecast recorded BEFORE its event, never edited or deleted (database triggers), hash-chained.
    One row per (event, model). An abstention is also a row, so unsuccessful or skipped cases stay visible."""
    __tablename__ = "prospective_forecast"
    __table_args__ = (UniqueConstraint("event_ref", "model"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    seq: Mapped[int] = mapped_column(Integer, unique=True)
    event_ref: Mapped[str] = mapped_column(String(40), index=True)  # sport_event.id
    sport: Mapped[str] = mapped_column(String(30), index=True)
    competition: Mapped[str] = mapped_column(String(80), index=True)
    home: Mapped[str | None] = mapped_column(String(120))
    away: Mapped[str | None] = mapped_column(String(120))
    event_date: Mapped[date] = mapped_column(Date, index=True)
    start_utc: Mapped[str | None] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(40), index=True)
    model_version: Mapped[str] = mapped_column(String(40))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    probs: Mapped[dict | None] = mapped_column(JSON)  # None when the model abstained
    abstain_reason: Mapped[str | None] = mapped_column(String(200))
    market: Mapped[dict | None] = mapped_column(JSON)  # de-vigged market view available at issue time, with source and phase
    features: Mapped[dict | None] = mapped_column(JSON)  # inputs, so the forecast can be audited
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


class PublishedPick(Base):
    """Permanent public record. Never updated or deleted; hash-chained so tampering is detectable."""
    __tablename__ = "published_pick"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    seq: Mapped[int] = mapped_column(Integer, unique=True)
    entry_id: Mapped[str] = mapped_column(String(32), unique=True)
    kind: Mapped[str] = mapped_column(String(10))
    tier: Mapped[str] = mapped_column(String(5), index=True)
    sport: Mapped[str] = mapped_column(String(30), index=True)
    competition: Mapped[str] = mapped_column(String(80), index=True)
    market: Mapped[str | None] = mapped_column(String(20), index=True)
    event_id: Mapped[str | None] = mapped_column(String(32), index=True)
    event_name: Mapped[str] = mapped_column(String(200))
    start_time: Mapped[str | None] = mapped_column(String(40))
    event_date: Mapped[date | None] = mapped_column(Date, index=True)
    observed_odds: Mapped[float | None] = mapped_column(Float)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    snapshot: Mapped[dict] = mapped_column(JSON)  # the complete published content
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


class PickSettlement(Base):
    __tablename__ = "pick_settlement"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    seq: Mapped[int] = mapped_column(Integer, unique=True)
    pick_id: Mapped[str] = mapped_column(ForeignKey("published_pick.id"), index=True)
    outcome: Mapped[str] = mapped_column(String(12))  # win|half_win|push|half_loss|loss|void
    profit_units: Mapped[float] = mapped_column(Float)  # per 1 unit staked, at the originally observed odds
    result_detail: Mapped[dict | None] = mapped_column(JSON)  # scores, legs
    closing_odds: Mapped[float | None] = mapped_column(Float)
    closing_source: Mapped[str | None] = mapped_column(String(80))
    settled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    settled_by: Mapped[str] = mapped_column(String(32))  # 'auto' or admin user id
    supersedes_id: Mapped[str | None] = mapped_column(String(32))
    reason: Mapped[str | None] = mapped_column(Text)  # required for a correction


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    actor_id: Mapped[str | None] = mapped_column(String(32), index=True)
    action: Mapped[str] = mapped_column(String(40), index=True)
    entity: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[str | None] = mapped_column(String(32))
    detail: Mapped[dict | None] = mapped_column(JSON)
    ip: Mapped[str | None] = mapped_column(String(45))


class NotificationOutbox(Base):
    """Approved-content distribution queue. No sender is configured, so rows stay 'pending_no_sender' until a
    mail provider is approved and connected."""
    __tablename__ = "notification_outbox"
    __table_args__ = (UniqueConstraint("user_id", "pick_id", "channel"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("app_user.id"), index=True)
    pick_id: Mapped[str] = mapped_column(String(32))
    channel: Mapped[str] = mapped_column(String(10), default="email")
    status: Mapped[str] = mapped_column(String(20), default="pending_no_sender")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AppSetting(Base):
    __tablename__ = "app_setting"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BridgeAck(Base):
    """What this engine has already told the website app, so a repeated run sends nothing twice.
    kind: published | settled. status for settled: booked | duplicate | mismatch | review."""
    __tablename__ = "bridge_ack"
    entry_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    kind: Mapped[str] = mapped_column(String(12), primary_key=True)
    status: Mapped[str] = mapped_column(String(12))
    detail: Mapped[str | None] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ExperimentRun(Base):
    """One execution of a pre-registered experiment. Never edited or deleted (database triggers): negative and inconclusive
    results stay on record. The same experiment can run again as the data grows; each run is a new row."""
    __tablename__ = "experiment_run"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    experiment_id: Mapped[str] = mapped_column(String(60), index=True)
    spec_version: Mapped[str] = mapped_column(String(20))
    code_version: Mapped[str] = mapped_column(String(40))
    params: Mapped[dict] = mapped_column(JSON)
    data_fingerprint: Mapped[str | None] = mapped_column(String(64))
    n_rows: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(24))  # completed | insufficient_data | failed
    verdict: Mapped[str | None] = mapped_column(String(40))
    result: Mapped[dict | None] = mapped_column(JSON)
    note: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


APPEND_ONLY = ("published_pick", "pick_settlement", "audit_log", "prospective_forecast", "experiment_run")
