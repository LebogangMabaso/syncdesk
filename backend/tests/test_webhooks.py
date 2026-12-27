import hashlib
import hmac
import json
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy.orm import Session

from syncdesk.config import Settings, get_settings
from syncdesk.main import app
from syncdesk.models import EventStatus, WebhookEvent
from syncdesk.webhooks import MAX_BODY_BYTES, signature_is_valid

SECRET = "made-up-test-secret"


def use_secret(secret: str) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(github_webhook_secret=secret)


@pytest.fixture(autouse=True)
def test_secret(client: TestClient) -> Iterator[None]:
    """Never use the real secret from a developer's .env file."""
    use_secret(SECRET)
    yield


def issue_payload(action: str = "opened") -> dict[str, Any]:
    return {
        "action": action,
        "issue": {
            "id": 5_000_000_000,
            "number": 7,
            "title": "Made-up issue",
            "body": None,
            "html_url": "https://github.com/example/demo/issues/7",
            "state": "open",
            "updated_at": "2026-01-02T03:04:05Z",
            "user": {"login": "someone"},
        },
        "repository": {"full_name": "example/demo", "private": True},
        "sender": {"login": "someone"},
    }


def sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def deliver(
    client: TestClient,
    payload: Any = None,
    *,
    event: str = "issues",
    delivery_id: str = "delivery-1",
    signature: str | None = None,
) -> Response:
    body = json.dumps(issue_payload() if payload is None else payload).encode()
    headers = {
        "X-GitHub-Event": event,
        "X-GitHub-Delivery": delivery_id,
        "X-Hub-Signature-256": sign(body) if signature is None else signature,
        "Content-Type": "application/json",
    }
    return client.post("/webhooks/github", content=body, headers=headers)


def test_signature_matches_githubs_published_example() -> None:
    # From GitHub's "Validating webhook deliveries" page.
    header = "sha256=757107ea0eb2509fc211221cce984b8a37570b6d7586c22c46f4379c8b043e17"
    assert signature_is_valid("It's a Secret to Everybody", b"Hello, World!", header)


@pytest.mark.parametrize("action", ["opened", "edited", "closed", "reopened"])
def test_a_signed_issue_event_is_queued(client: TestClient, session: Session, action: str) -> None:
    response = deliver(client, issue_payload(action))

    assert response.status_code == 202
    assert response.json() == {"result": "queued"}
    event = session.query(WebhookEvent).one()
    assert event.delivery_id == "delivery-1"
    assert event.action == action
    assert event.status == EventStatus.QUEUED
    assert event.github_issue_id == 5_000_000_000
    assert event.issue_updated_at == datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    assert event.payload["issue"]["title"] == "Made-up issue"


def test_only_the_fields_we_need_are_stored(client: TestClient, session: Session) -> None:
    deliver(client)

    payload = session.query(WebhookEvent).one().payload
    assert payload["repository"] == {"full_name": "example/demo"}
    assert "sender" not in payload
    assert "user" not in payload["issue"]


def test_a_repeated_delivery_is_stored_once(client: TestClient, session: Session) -> None:
    deliver(client)
    response = deliver(client)

    assert response.status_code == 202
    assert response.json() == {"result": "duplicate"}
    assert session.query(WebhookEvent).count() == 1


def test_copies_arriving_together_are_stored_once(client: TestClient, session: Session) -> None:
    # Checking for a duplicate before saving would pass the test above but fail this
    # one. A race depends on timing, so run several rounds to be sure of hitting it.
    rounds = 10
    with ThreadPoolExecutor(max_workers=10) as pool:
        for number in range(rounds):
            delivery_id = f"round-{number}"
            copies = [pool.submit(deliver, client, delivery_id=delivery_id) for _ in range(10)]
            responses = [copy.result() for copy in copies]

            assert [response.status_code for response in responses] == [202] * 10
            results = Counter(response.json()["result"] for response in responses)
            assert results == {"queued": 1, "duplicate": 9}

    assert session.query(WebhookEvent).count() == rounds


@pytest.mark.parametrize("signature", ["", "sha256=wrong", "sha256=é", sign(b"other body")])
def test_a_bad_signature_is_refused(client: TestClient, session: Session, signature: str) -> None:
    body = json.dumps(issue_payload()).encode()
    headers = {
        b"X-GitHub-Event": b"issues",
        b"X-GitHub-Delivery": b"delivery-1",
        b"X-Hub-Signature-256": signature.encode(),
    }
    response = client.post("/webhooks/github", content=body, headers=headers)

    assert response.status_code == 401
    assert session.query(WebhookEvent).count() == 0


def test_webhooks_are_refused_when_no_secret_is_set(client: TestClient, session: Session) -> None:
    use_secret("")
    body = json.dumps(issue_payload()).encode()
    response = deliver(client, signature=sign(body, secret=""))

    assert response.status_code == 503
    assert session.query(WebhookEvent).count() == 0


@pytest.mark.parametrize("event", ["ping", "push"])
def test_other_events_are_ignored(client: TestClient, session: Session, event: str) -> None:
    response = deliver(client, {"zen": "Keep it logically awesome."}, event=event)

    assert response.status_code == 202
    assert response.json() == {"result": "ignored"}
    assert session.query(WebhookEvent).count() == 0


def test_an_unexpected_shape_is_refused_without_logging_contents(
    client: TestClient, session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    payload = issue_payload()
    payload["issue"]["id"] = "private words"
    response = deliver(client, payload)

    assert response.status_code == 422
    assert "issue.id" in caplog.text
    assert "private words" not in caplog.text + response.text
    assert session.query(WebhookEvent).count() == 0


def test_a_huge_body_is_refused(client: TestClient) -> None:
    response = client.post("/webhooks/github", content=b"x" * (MAX_BODY_BYTES + 1))

    assert response.status_code == 413
