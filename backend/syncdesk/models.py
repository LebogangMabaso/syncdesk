from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    TypeDecorator,
    false,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class UTCDateTime(TypeDecorator[datetime]):
    """Store UTC and always return timezone-aware datetimes.

    SQLite drops the timezone and PostgreSQL keeps it. Without this, comparing a
    loaded value with datetime.now(UTC) would work on one and crash on the other.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetime: pass a timezone-aware value")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


class Base(DeclarativeBase):
    pass


class EventStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    SYNCED = "synced"
    SKIPPED = "skipped"
    RETRYING = "retrying"
    NEEDS_ATTENTION = "needs_attention"


class WebhookEvent(Base):
    """One row per GitHub delivery. This table is also the job queue."""

    __tablename__ = "webhook_events"
    __table_args__ = (
        # The worker will repeatedly ask "which events are due now?"
        Index("ix_webhook_events_status_next_attempt_at", "status", "next_attempt_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # The unique constraint is what stops one delivery being stored twice.
    delivery_id: Mapped[str] = mapped_column(String(64), unique=True)
    action: Mapped[str] = mapped_column(String(32))
    # GitHub IDs can exceed a 32-bit integer.
    github_issue_id: Mapped[int] = mapped_column(BigInteger, index=True)
    issue_updated_at: Mapped[datetime] = mapped_column(UTCDateTime)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)

    status: Mapped[str] = mapped_column(String(32), default=EventStatus.QUEUED)
    attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    leased_until: Mapped[datetime | None] = mapped_column(UTCDateTime)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_detail: Mapped[str | None] = mapped_column(Text)

    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=lambda: datetime.now(UTC))


class IssueCard(Base):
    """Links one GitHub issue to at most one Trello card."""

    __tablename__ = "issue_cards"

    id: Mapped[int] = mapped_column(primary_key=True)
    github_issue_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    trello_card_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    # Set just before asking Trello for a new card. If it is set but there is no card
    # ID, an earlier request may or may not have worked, so never create blindly.
    create_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # A person checked the board and said a new card is fine. Used up by the next create.
    create_confirmed: Mapped[bool] = mapped_column(default=False, server_default=false())
    # The newest version of the issue already on the card. Older events are skipped.
    last_applied_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_applied_action: Mapped[str | None] = mapped_column(String(32))
    # Only one event per issue is processed at a time.
    leased_until: Mapped[datetime | None] = mapped_column(UTCDateTime)


class AttemptOutcome(StrEnum):
    SYNCED = "synced"
    SKIPPED = "skipped"
    FAILED = "failed"
    INTERRUPTED = "interrupted"


class SyncAttempt(Base):
    """One row per try, written before the try starts, so a crash leaves a trace."""

    __tablename__ = "sync_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("webhook_events.id"), index=True)
    number: Mapped[int]
    started_at: Mapped[datetime] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    outcome: Mapped[str | None] = mapped_column(String(32))
    http_status: Mapped[int | None]
    error_code: Mapped[str | None] = mapped_column(String(64))


class LoginSession(Base):
    """One row per signed-in browser. Signing out deletes it."""

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Only a hash, so someone who reads the database cannot sign in with it.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
