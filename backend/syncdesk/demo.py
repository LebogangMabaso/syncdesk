"""Everything the public demo needs: made-up events and a pretend Trello.

Nothing here comes from a real repository, person or company.
"""

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx2
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from syncdesk.config import Settings
from syncdesk.errors import ErrorCode
from syncdesk.models import AttemptOutcome, EventStatus, IssueCard, SyncAttempt, WebhookEvent
from syncdesk.trello import TrelloClient

DELIVERY_PREFIX = "demo-"
RESET_AFTER = timedelta(minutes=10)


@dataclass
class Story:
    title: str
    repository: str = "sunny-bakery/shop"
    action: str = "opened"
    minutes_ago: int = 60
    status: EventStatus = EventStatus.SYNCED
    # (error, HTTP status) for each failed attempt, oldest first
    failures: tuple[tuple[ErrorCode, int | None], ...] = ()


STORIES = [
    Story(
        "Checkout button hidden behind the cookie banner",
        minutes_ago=4,
        status=EventStatus.RETRYING,
        failures=((ErrorCode.RATE_LIMITED, 429), (ErrorCode.TRELLO_DOWN, 503)),
    ),
    Story(
        "Cake photos load slowly on phones",
        minutes_ago=18,
        status=EventStatus.NEEDS_ATTENTION,
        failures=((ErrorCode.BAD_CREDENTIALS, 401),),
    ),
    Story(
        "Add a gluten-free filter",
        minutes_ago=95,
        status=EventStatus.NEEDS_ATTENTION,
        failures=((ErrorCode.TIMEOUT, None),) + ((ErrorCode.CREATE_UNCLEAR, None),) * 4,
    ),
    Story("Opening hours are wrong on public holidays", action="closed", minutes_ago=120),
    Story(
        "Opening hours are wrong on public holidays",
        action="edited",
        minutes_ago=121,
        status=EventStatus.SKIPPED,
    ),
    Story(
        "Email receipts show the wrong total",
        minutes_ago=180,
        failures=((ErrorCode.TIMEOUT, None),),
    ),
    Story("Let customers choose a pickup time", minutes_ago=240),
    Story("Van tracker shows yesterday's route", "sunny-bakery/deliveries", minutes_ago=300),
    Story("Support right-to-left languages", "sunny-bakery/shop", "reopened", 420),
    Story("Printer label cuts off long names", "sunny-bakery/deliveries", "closed", 600),
    Story("Typo on the about page", action="closed", minutes_ago=1500),
    Story("Export orders as a spreadsheet", minutes_ago=2900),
]


def reset_demo(engine: Engine, now: datetime) -> None:
    """Put the made-up events back as they were."""
    with Session(engine) as session:
        real = session.scalar(
            select(WebhookEvent.id)
            .where(~WebhookEvent.delivery_id.startswith(DELIVERY_PREFIX))
            .limit(1)
        )
        if real is not None:
            raise RuntimeError(
                "DEMO_MODE is on, but this database holds real events. "
                "Nothing was changed. Use an empty database for the demo."
            )
        for table in (SyncAttempt, WebhookEvent, IssueCard):
            session.execute(delete(table))
        # Fixed ids, so a link someone has open still works after a reset.
        for number, story in enumerate(reversed(STORIES), start=1):
            add_story(session, number, story, now)
        session.commit()


def add_story(session: Session, number: int, story: Story, now: datetime) -> None:
    received = now - timedelta(minutes=story.minutes_ago)
    is_retrying = story.status == EventStatus.RETRYING
    last_error = story.failures[-1][0] if story.failures else None
    is_unfinished = story.status in (EventStatus.RETRYING, EventStatus.NEEDS_ATTENTION)
    session.add(
        WebhookEvent(
            id=number,
            delivery_id=f"{DELIVERY_PREFIX}{number}",
            action=story.action,
            github_issue_id=number,
            issue_updated_at=received,
            payload={
                "issue": {
                    "id": number,
                    "number": 40 + number,
                    "title": story.title,
                    "body": "Made-up text for the demo.",
                    "html_url": "https://example.com/made-up-issue",
                    "state": "closed" if story.action == "closed" else "open",
                },
                "repository": {"full_name": story.repository},
            },
            status=story.status,
            attempts=len(story.failures) + (story.status == EventStatus.SYNCED),
            next_attempt_at=now + timedelta(minutes=25) if is_retrying else None,
            error_code=last_error if is_unfinished else None,
            received_at=received,
        )
    )
    session.flush()
    outcomes: list[tuple[AttemptOutcome, ErrorCode | None, int | None]] = [
        (AttemptOutcome.FAILED, code, http_status) for code, http_status in story.failures
    ]
    if story.status == EventStatus.SYNCED:
        outcomes.append((AttemptOutcome.SYNCED, None, None))
    started = received
    for index, (outcome, code, http_status) in enumerate(outcomes, start=1):
        session.add(
            SyncAttempt(
                event_id=number,
                number=index,
                started_at=started,
                finished_at=started + timedelta(seconds=1),
                outcome=outcome,
                error_code=code,
                http_status=http_status,
            )
        )
        started += timedelta(minutes=1)
    if last_error == ErrorCode.CREATE_UNCLEAR:
        session.add(IssueCard(github_issue_id=number, create_started_at=received))


_last_reset: datetime | None = None
_reset_lock = threading.Lock()


def reset_demo_if_old(engine: Engine, now: datetime) -> None:
    """Called when a visitor arrives, so they do not find everything already fixed."""
    global _last_reset
    with _reset_lock:
        if _last_reset is None or now - _last_reset >= RESET_AFTER:
            reset_demo(engine, now)
            _last_reset = now


class PretendTrello(httpx2.BaseTransport):
    """Agrees to everything and sends nothing over the network."""

    def handle_request(self, request: httpx2.Request) -> httpx2.Response:
        if request.method == "GET":
            return httpx2.Response(200, json=[])
        return httpx2.Response(200, json={"id": uuid.uuid4().hex})


def demo_trello() -> TrelloClient:
    # Fixed settings: even if real keys are in .env, the demo does not read them.
    settings = Settings(
        _env_file=None,
        trello_api_key="demo",
        trello_token="demo",
        trello_board_id="demo",
        trello_todo_list_id="to-do",
        trello_done_list_id="done",
    )
    return TrelloClient(settings, transport=PretendTrello())
