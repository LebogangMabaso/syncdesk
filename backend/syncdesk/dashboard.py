"""What the dashboard reads, and the Retry button. Everything here needs a sign-in."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.orm import Session

from syncdesk.auth import require_session
from syncdesk.db import get_session
from syncdesk.errors import EXPLANATIONS, ErrorCode
from syncdesk.models import EventStatus, IssueCard, SyncAttempt, WebhookEvent

router = APIRouter(prefix="/api", dependencies=[Depends(require_session)])

PAGE_SIZE = 20
CAN_RETRY = (EventStatus.RETRYING, EventStatus.NEEDS_ATTENTION)

DbSession = Annotated[Session, Depends(get_session)]


class Filter(StrEnum):
    WAITING = "waiting"  # queued or processing: no result yet
    SYNCED = "synced"
    RETRYING = "retrying"
    NEEDS_ATTENTION = "needs_attention"
    SKIPPED = "skipped"


STATUSES_FOR = {
    Filter.WAITING: (EventStatus.QUEUED, EventStatus.PROCESSING),
    Filter.SYNCED: (EventStatus.SYNCED,),
    Filter.RETRYING: (EventStatus.RETRYING,),
    Filter.NEEDS_ATTENTION: (EventStatus.NEEDS_ATTENTION,),
    Filter.SKIPPED: (EventStatus.SKIPPED,),
}


class EventSummary(BaseModel):
    id: int
    status: EventStatus
    action: str
    repository: str
    issue_number: int
    issue_title: str
    received_at: datetime
    next_attempt_at: datetime | None


class EventPage(BaseModel):
    counts: dict[Filter, int]
    events: list[EventSummary]
    total: int
    page: int
    pages: int


class Problem(BaseModel):
    code: ErrorCode
    what_happened: str
    what_to_do: str


class Attempt(BaseModel):
    started_at: datetime
    finished_at: datetime | None
    outcome: str | None
    http_status: int | None
    what_happened: str | None
    after_manual_retry: bool


class EventDetail(EventSummary):
    issue_url: str
    problem: Problem | None
    can_retry: bool
    can_confirm_new_card: bool
    attempts: list[Attempt]


class RetryRequest(BaseModel):
    # Only for create_unclear: "I checked the board and there is no card".
    confirm_new_card: bool = False


def summary_fields(event: WebhookEvent) -> dict[str, object]:
    issue = event.payload["issue"]
    return {
        "id": event.id,
        "status": event.status,
        "action": event.action,
        "repository": event.payload["repository"]["full_name"],
        "issue_number": issue["number"],
        "issue_title": issue["title"],
        "received_at": event.received_at,
        "next_attempt_at": event.next_attempt_at,
    }


def matches_search(text: str) -> ColumnElement[bool]:
    title = WebhookEvent.payload["issue"]["title"].as_string()
    repository = WebhookEvent.payload["repository"]["full_name"].as_string()
    # autoescape: someone typing % or _ means that character, not a wildcard.
    options = [
        title.icontains(text, autoescape=True),
        repository.icontains(text, autoescape=True),
    ]
    number = text.removeprefix("#")
    if number.isascii() and number.isdigit():
        options.append(WebhookEvent.payload["issue"]["number"].as_string() == number)
    return or_(*options)


@router.get("/events")
def list_events(
    session: DbSession,
    status: Filter | None = None,
    q: Annotated[str, Query(max_length=200)] = "",
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
) -> EventPage:
    by_status = dict(
        session.execute(
            select(WebhookEvent.status, func.count()).group_by(WebhookEvent.status)
        ).all()
    )
    counts = {name: sum(by_status.get(s, 0) for s in STATUSES_FOR[name]) for name in Filter}

    conditions = []
    if status:
        conditions.append(WebhookEvent.status.in_(STATUSES_FOR[status]))
    if text := q.strip():
        conditions.append(matches_search(text))
    total = session.scalar(select(func.count(WebhookEvent.id)).where(*conditions)) or 0
    events = session.scalars(
        select(WebhookEvent)
        .where(*conditions)
        .order_by(WebhookEvent.id.desc())
        .limit(PAGE_SIZE)
        .offset((page - 1) * PAGE_SIZE)
    )
    return EventPage(
        counts=counts,
        events=[EventSummary.model_validate(summary_fields(event)) for event in events],
        total=total,
        page=page,
        pages=max(1, -(-total // PAGE_SIZE)),
    )


def get_event_or_404(session: Session, event_id: int) -> WebhookEvent:
    event = session.get(WebhookEvent, event_id)
    if event is None:
        raise HTTPException(404, "Event not found")
    return event


@router.get("/events/{event_id}")
def get_event(session: DbSession, event_id: int) -> EventDetail:
    event = get_event_or_404(session, event_id)
    attempts = session.scalars(
        select(SyncAttempt).where(SyncAttempt.event_id == event_id).order_by(SyncAttempt.id)
    ).all()
    problem = None
    if event.error_code:
        code = ErrorCode(event.error_code)
        problem = Problem(code=code, **vars(EXPLANATIONS[code]))
    return EventDetail.model_validate(
        {
            **summary_fields(event),
            "issue_url": event.payload["issue"]["html_url"],
            "problem": problem,
            "can_retry": event.status in CAN_RETRY,
            "can_confirm_new_card": event.status == EventStatus.NEEDS_ATTENTION
            and event.error_code == ErrorCode.CREATE_UNCLEAR,
            "attempts": [
                Attempt(
                    started_at=attempt.started_at,
                    finished_at=attempt.finished_at,
                    outcome=attempt.outcome,
                    http_status=attempt.http_status,
                    what_happened=EXPLANATIONS[ErrorCode(attempt.error_code)].what_happened
                    if attempt.error_code
                    else None,
                    # Pressing Retry starts the count again at 1.
                    after_manual_retry=index > 0 and attempt.number == 1,
                )
                for index, attempt in enumerate(attempts)
            ],
        }
    )


@router.post("/events/{event_id}/retry", status_code=202)
def retry_event(session: DbSession, event_id: int, body: RetryRequest) -> None:
    """Put the event back in the queue with five fresh attempts."""
    event = get_event_or_404(session, event_id)
    allowed = [WebhookEvent.id == event_id, WebhookEvent.status.in_(CAN_RETRY)]
    if body.confirm_new_card:
        allowed = [
            WebhookEvent.id == event_id,
            WebhookEvent.status == EventStatus.NEEDS_ATTENTION,
            WebhookEvent.error_code == ErrorCode.CREATE_UNCLEAR,
        ]
    # One UPDATE that checks and changes together, so a double click queues it once.
    changed = session.execute(
        update(WebhookEvent)
        .where(*allowed)
        .values(
            status=EventStatus.QUEUED,
            attempts=0,
            next_attempt_at=None,
            error_code=None,
            error_detail=None,
        )
    )
    if changed.rowcount != 1:
        session.rollback()
        raise HTTPException(409, "This event cannot be retried right now")
    if body.confirm_new_card:
        session.execute(
            update(IssueCard)
            .where(
                IssueCard.github_issue_id == event.github_issue_id,
                IssueCard.trello_card_id.is_(None),
            )
            .values(create_confirmed=True)
        )
    session.commit()
