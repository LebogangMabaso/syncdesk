from datetime import UTC, datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from syncdesk.models import EventStatus, WebhookEvent


def make_event(delivery_id: str = "delivery-1", **changes: object) -> WebhookEvent:
    values = {
        "delivery_id": delivery_id,
        "action": "opened",
        "github_issue_id": 5_000_000_000,  # bigger than a 32-bit integer
        "issue_updated_at": datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        "payload": {"issue": {"title": "Made-up issue"}},
    }
    return WebhookEvent(**(values | changes))


def test_event_survives_a_round_trip(session: Session) -> None:
    session.add(make_event())
    session.commit()
    session.expire_all()

    event = session.query(WebhookEvent).one()
    assert event.status == EventStatus.QUEUED
    assert event.attempts == 0
    assert event.github_issue_id == 5_000_000_000
    assert event.payload == {"issue": {"title": "Made-up issue"}}


def test_the_database_rejects_a_repeated_delivery_id(session: Session) -> None:
    session.add(make_event("same-id"))
    session.commit()

    session.add(make_event("same-id"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_times_come_back_as_utc(session: Session) -> None:
    johannesburg = timezone(timedelta(hours=2))
    session.add(make_event(issue_updated_at=datetime(2026, 1, 2, 5, 0, tzinfo=johannesburg)))
    session.commit()
    session.expire_all()

    loaded = session.query(WebhookEvent).one().issue_updated_at
    assert loaded == datetime(2026, 1, 2, 3, 0, tzinfo=UTC)
    assert loaded.utcoffset() == timedelta(0)


def test_times_without_a_timezone_are_refused(session: Session) -> None:
    session.add(make_event(issue_updated_at=datetime(2026, 1, 2)))
    with pytest.raises(StatementError, match="Naive datetime"):
        session.commit()


def test_migrations_match_the_models(engine: Engine, alembic_config: Config) -> None:
    # Fails if someone changes a model and forgets the migration.
    command.check(alembic_config)
