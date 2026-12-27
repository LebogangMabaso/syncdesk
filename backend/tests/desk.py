"""Shorthand for tests: receive events, run the worker, look at results."""

from datetime import UTC, datetime, timedelta

from fake_trello import FakeTrello
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from syncdesk.models import SyncAttempt, WebhookEvent
from syncdesk.worker import RETRY_WAITS, process_next

START = datetime(2026, 1, 1, tzinfo=UTC)
ISSUE_TIME = datetime(2025, 12, 31, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


class Desk:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.trello = FakeTrello()
        self.clock = Clock()
        self.received = 0

    def receive(
        self,
        action: str = "opened",
        *,
        minute: int = 0,
        issue_id: int = 1,
        title: str = "Made-up issue",
        body: str | None = "Made-up text",
        state: str | None = None,
    ) -> int:
        self.received += 1
        issue = {
            "id": issue_id,
            "number": issue_id,
            "title": title,
            "body": body,
            "html_url": f"https://github.com/example/demo/issues/{issue_id}",
            "state": state or ("closed" if action == "closed" else "open"),
        }
        with Session(self.engine) as session:
            event = WebhookEvent(
                delivery_id=f"delivery-{self.received}",
                action=action,
                github_issue_id=issue_id,
                issue_updated_at=ISSUE_TIME + timedelta(minutes=minute),
                payload={"issue": issue, "repository": {"full_name": "example/demo"}},
            )
            session.add(event)
            session.commit()
            return event.id

    def step(self) -> bool:
        return process_next(self.engine, self.trello.client, self.clock)

    def run_until_idle(self) -> None:
        while self.step():
            pass

    def run_through_all_retries(self) -> None:
        for wait in [timedelta(0), *RETRY_WAITS, timedelta(days=1)]:
            self.clock.now += wait * 1.2
            self.run_until_idle()

    def event(self, event_id: int) -> WebhookEvent:
        with Session(self.engine) as session:
            return session.get_one(WebhookEvent, event_id)

    def attempts(self, event_id: int) -> list[tuple[int, str | None, str | None]]:
        with Session(self.engine) as session:
            rows = session.scalars(
                select(SyncAttempt).where(SyncAttempt.event_id == event_id).order_by(SyncAttempt.id)
            )
            return [(row.number, row.outcome, row.error_code) for row in rows]
