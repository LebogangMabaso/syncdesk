from datetime import UTC, datetime, timedelta

import pytest
from desk import Desk
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from syncdesk import demo
from syncdesk.config import Settings, get_settings
from syncdesk.demo import STORIES, demo_trello, reset_demo, reset_demo_if_old
from syncdesk.main import app
from syncdesk.models import EventStatus, WebhookEvent
from syncdesk.worker import process_next

NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture(autouse=True)
def fresh_reset_timer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(demo, "_last_reset", None)


def statuses(engine: Engine) -> dict[str, int]:
    with Session(engine) as session:
        rows = session.execute(
            select(WebhookEvent.status, func.count()).group_by(WebhookEvent.status)
        )
        return dict(rows.all())


def test_visitors_can_look_around_without_a_password(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        demo_mode=True, github_webhook_secret="made-up"
    )
    assert client.get("/api/options").json() == {"demo": True}
    token = client.post("/api/demo-session").json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/events", headers=headers).json()["total"] == len(STORIES)
    for event_id in range(1, len(STORIES) + 1):
        assert client.get(f"/api/events/{event_id}", headers=headers).status_code == 200

    assert client.post("/webhooks/github", content=b"{}").status_code == 503


def test_every_status_a_visitor_should_see_is_there(engine: Engine) -> None:
    reset_demo(engine, NOW)
    assert set(statuses(engine)) == {
        EventStatus.SYNCED,
        EventStatus.SKIPPED,
        EventStatus.RETRYING,
        EventStatus.NEEDS_ATTENTION,
    }


def test_the_pretend_trello_lets_the_waiting_event_finish(engine: Engine) -> None:
    reset_demo(engine, NOW)
    before = statuses(engine)
    assert not process_next(engine, demo_trello(), lambda: NOW)
    assert process_next(engine, demo_trello(), lambda: NOW + timedelta(hours=1))
    assert statuses(engine)[EventStatus.SYNCED] == before[EventStatus.SYNCED] + 1


def test_the_demo_is_put_back_but_not_more_often_than_every_10_minutes(engine: Engine) -> None:
    reset_demo_if_old(engine, NOW)
    process_next(engine, demo_trello(), lambda: NOW + timedelta(hours=1))
    assert EventStatus.RETRYING not in statuses(engine)

    reset_demo_if_old(engine, NOW + timedelta(minutes=9))
    assert EventStatus.RETRYING not in statuses(engine)
    reset_demo_if_old(engine, NOW + timedelta(minutes=10))
    assert EventStatus.RETRYING in statuses(engine)


def test_the_demo_refuses_to_touch_real_events(desk: Desk) -> None:
    event_id = desk.receive()
    with pytest.raises(RuntimeError, match="real events"):
        reset_demo(desk.engine, NOW)
    assert desk.event(event_id).status == EventStatus.QUEUED
