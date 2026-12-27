from datetime import UTC, datetime
from typing import Any

import pytest
from desk import Desk
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from syncdesk.dashboard import PAGE_SIZE
from syncdesk.errors import ErrorCode
from syncdesk.models import EventStatus, IssueCard, WebhookEvent


@pytest.fixture(autouse=True)
def use_a_signed_in_client(signed_in: TestClient) -> None:
    """Every test here is signed in. test_auth.py checks what happens without."""


def add(session: Session, number: int = 1, **changes: Any) -> int:
    title = changes.pop("title", f"Made-up issue {number}")
    values: dict[str, Any] = {
        "delivery_id": f"d-{number}",
        "action": "opened",
        "github_issue_id": number,
        "issue_updated_at": datetime(2026, 1, 1, tzinfo=UTC),
        "payload": {
            "issue": {
                "number": number,
                "title": title,
                "body": None,
                "html_url": f"https://github.com/example/demo/issues/{number}",
                "state": "open",
            },
            "repository": {"full_name": "example/demo"},
        },
    }
    event = WebhookEvent(**(values | changes))
    session.add(event)
    session.commit()
    return event.id


def titles(client: TestClient, **params: Any) -> list[str]:
    response = client.get("/api/events", params=params)
    assert response.status_code == 200
    return [event["issue_title"] for event in response.json()["events"]]


def test_an_empty_desk(client: TestClient) -> None:
    body = client.get("/api/events").json()
    assert body["events"] == []
    assert (body["total"], body["page"], body["pages"]) == (0, 1, 1)
    assert set(body["counts"].values()) == {0}


def test_counts_cover_everything_and_filters_narrow_the_list(
    client: TestClient, session: Session
) -> None:
    for number, status in enumerate(EventStatus, start=1):
        add(session, number, status=status, title=status)

    body = client.get("/api/events", params={"status": "needs_attention"}).json()
    assert body["counts"] == {
        "waiting": 2,
        "synced": 1,
        "retrying": 1,
        "needs_attention": 1,
        "skipped": 1,
    }
    assert [event["status"] for event in body["events"]] == ["needs_attention"]
    assert titles(client, status="waiting") == ["processing", "queued"]


def test_search_looks_at_title_repository_and_number(client: TestClient, session: Session) -> None:
    add(session, 1, title="Login is broken")
    add(session, 12, title="Add 100% more tests")

    assert titles(client, q="LOGIN") == ["Login is broken"]
    assert titles(client, q="#12") == ["Add 100% more tests"]
    assert titles(client, q="1") == ["Add 100% more tests", "Login is broken"]
    assert titles(client, q="%") == ["Add 100% more tests"]
    assert len(titles(client, q="example/demo")) == 2
    assert titles(client, q="nothing like this") == []


def test_newest_first_in_pages(client: TestClient, session: Session) -> None:
    for number in range(1, PAGE_SIZE + 3):
        add(session, number)

    assert titles(client)[0] == f"Made-up issue {PAGE_SIZE + 2}"
    assert titles(client, page=2) == ["Made-up issue 2", "Made-up issue 1"]
    assert client.get("/api/events").json()["pages"] == 2


@pytest.mark.parametrize("params", [{"status": "nonsense"}, {"page": 0}, {"q": "x" * 201}])
def test_bad_filters_are_refused(client: TestClient, params: dict[str, Any]) -> None:
    assert client.get("/api/events", params=params).status_code == 422


def test_an_unknown_event_is_404(client: TestClient) -> None:
    assert client.get("/api/events/999").status_code == 404
    assert client.post("/api/events/999/retry", json={}).status_code == 404


def test_detail_explains_the_problem_and_retry_fixes_it(
    client: TestClient,
    desk: Desk,
) -> None:
    event_id = desk.receive()
    desk.trello.failures = [401]
    desk.run_until_idle()

    detail = client.get(f"/api/events/{event_id}").json()
    assert detail["status"] == "needs_attention"
    assert detail["problem"]["code"] == "bad_credentials"
    assert "TRELLO_TOKEN" in detail["problem"]["what_to_do"]
    assert detail["can_retry"] and not detail["can_confirm_new_card"]

    assert client.post(f"/api/events/{event_id}/retry", json={}).status_code == 202
    assert client.post(f"/api/events/{event_id}/retry", json={}).status_code == 409
    desk.run_until_idle()

    detail = client.get(f"/api/events/{event_id}").json()
    assert (detail["status"], detail["problem"], detail["can_retry"]) == ("synced", None, False)
    assert [(a["outcome"], a["after_manual_retry"]) for a in detail["attempts"]] == [
        ("failed", False),
        ("synced", True),
    ]


@pytest.mark.parametrize("status", [EventStatus.QUEUED, EventStatus.PROCESSING, EventStatus.SYNCED])
def test_only_failed_events_can_be_retried(
    client: TestClient, session: Session, status: EventStatus
) -> None:
    event_id = add(session, status=status)
    assert client.post(f"/api/events/{event_id}/retry", json={}).status_code == 409


def unclear_event(desk: Desk) -> int:
    event_id = desk.receive()
    desk.trello.failures = [500]
    desk.run_through_all_retries()
    assert desk.event(event_id).error_code == ErrorCode.CREATE_UNCLEAR
    return event_id


def test_a_plain_retry_never_creates_after_an_unclear_create(
    client: TestClient,
    desk: Desk,
) -> None:
    event_id = unclear_event(desk)
    client.post(f"/api/events/{event_id}/retry", json={})
    desk.run_through_all_retries()

    assert desk.trello.cards == {}
    assert desk.event(event_id).status == EventStatus.NEEDS_ATTENTION


def test_a_confirmed_retry_looks_once_more_then_creates(
    client: TestClient,
    desk: Desk,
    session: Session,
) -> None:
    event_id = unclear_event(desk)
    assert client.get(f"/api/events/{event_id}").json()["can_confirm_new_card"]
    desk.trello.calls.clear()
    client.post(f"/api/events/{event_id}/retry", json={"confirm_new_card": True})
    desk.run_until_idle()

    assert desk.trello.calls == ["GET /boards/board/cards/all", "POST /cards"]
    assert desk.trello.only_card
    assert desk.event(event_id).status == EventStatus.SYNCED
    assert session.scalars(select(IssueCard.create_confirmed)).one() is False


def test_one_confirmation_allows_only_one_create(
    client: TestClient,
    desk: Desk,
) -> None:
    event_id = unclear_event(desk)
    client.post(f"/api/events/{event_id}/retry", json={"confirm_new_card": True})
    desk.trello.calls.clear()
    desk.trello.failures = [None, 500]  # the search works, then the create fails
    desk.run_through_all_retries()

    assert desk.trello.calls.count("POST /cards") == 1
    assert desk.event(event_id).error_code == ErrorCode.CREATE_UNCLEAR


def test_confirming_is_refused_for_other_problems(
    client: TestClient,
    desk: Desk,
) -> None:
    event_id = desk.receive()
    desk.trello.failures = [401]
    desk.run_until_idle()
    response = client.post(f"/api/events/{event_id}/retry", json={"confirm_new_card": True})
    assert response.status_code == 409
