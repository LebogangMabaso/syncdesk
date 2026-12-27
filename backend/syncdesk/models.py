from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, Index, String, Text, TypeDecorator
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
