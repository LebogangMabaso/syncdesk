"""Take events from the database one at a time and sync them to Trello.

The database is the queue. A worker takes an event by writing a lease (a time limit)
on it. If the worker dies, the lease runs out and the event is picked up again.
"""

import logging
import random
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from syncdesk.config import Settings
from syncdesk.db import get_engine
from syncdesk.demo import demo_trello, reset_demo
from syncdesk.errors import ErrorCode
from syncdesk.models import AttemptOutcome, EventStatus, IssueCard, SyncAttempt, WebhookEvent
from syncdesk.sync import sync_event
from syncdesk.trello import TrelloClient, TrelloError

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
# The wait after attempts 1, 2, 3 and 4. After attempt 5 a person has to look.
RETRY_WAITS = [
    timedelta(seconds=30),
    timedelta(minutes=2),
    timedelta(minutes=10),
    timedelta(minutes=30),
]
# Much longer than the few 10-second Trello calls one attempt makes.
LEASE = timedelta(minutes=2)
IDLE_SECONDS = 2.0


def utc_now() -> datetime:
    return datetime.now(UTC)


def wait_before_retry(attempts: int) -> timedelta:
    # Up to 10% extra, so events that failed together do not all retry together.
    return RETRY_WAITS[attempts - 1] * random.uniform(1, 1.1)


@dataclass
class Job:
    event: WebhookEvent
    card: IssueCard
    attempt: SyncAttempt
    lease: datetime


def recover_interrupted(session: Session, now: datetime) -> None:
    """Free events whose worker died before finishing them."""
    stale = (WebhookEvent.status == EventStatus.PROCESSING, WebhookEvent.leased_until < now)
    session.execute(
        update(SyncAttempt)
        .where(
            SyncAttempt.finished_at.is_(None),
            SyncAttempt.event_id.in_(select(WebhookEvent.id).where(*stale)),
        )
        .values(
            finished_at=now,
            outcome=AttemptOutcome.INTERRUPTED,
            error_code=ErrorCode.INTERRUPTED,
        )
    )
    freed = {"leased_until": None, "error_code": ErrorCode.INTERRUPTED, "error_detail": None}
    session.execute(
        update(WebhookEvent)
        .where(*stale, WebhookEvent.attempts >= MAX_ATTEMPTS)
        .values(status=EventStatus.NEEDS_ATTENTION, next_attempt_at=None, **freed)
    )
    session.execute(
        update(WebhookEvent)
        .where(*stale)
        .values(status=EventStatus.RETRYING, next_attempt_at=now, **freed)
    )
    session.commit()


def get_or_create_issue_card(session: Session, github_issue_id: int) -> IssueCard:
    query = select(IssueCard).where(IssueCard.github_issue_id == github_issue_id)
    card = session.scalar(query)
    if card is None:
        session.add(IssueCard(github_issue_id=github_issue_id))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()  # another worker added it first
        card = session.scalars(query).one()
    return card


def claim_next(session: Session, now: datetime) -> Job | None:
    """Take the oldest event that is due, unless its issue is already being worked on."""
    is_due = (
        WebhookEvent.status.in_([EventStatus.QUEUED, EventStatus.RETRYING]),
        or_(WebhookEvent.next_attempt_at.is_(None), WebhookEvent.next_attempt_at <= now),
    )
    issue_is_busy = (
        select(IssueCard.id)
        .where(
            IssueCard.github_issue_id == WebhookEvent.github_issue_id,
            IssueCard.leased_until >= now,
        )
        .exists()
    )
    lease = now + LEASE
    while True:
        event = session.scalar(
            select(WebhookEvent).where(*is_due, ~issue_is_busy).order_by(WebhookEvent.id).limit(1)
        )
        if event is None:
            session.rollback()
            return None
        card = get_or_create_issue_card(session, event.github_issue_id)

        # The WHERE repeats the checks, so if two workers race only one changes a row.
        took_event = session.execute(
            update(WebhookEvent)
            .where(WebhookEvent.id == event.id, *is_due)
            .values(
                status=EventStatus.PROCESSING,
                attempts=WebhookEvent.attempts + 1,
                leased_until=lease,
            )
        )
        took_issue = session.execute(
            update(IssueCard)
            .where(
                IssueCard.id == card.id,
                or_(IssueCard.leased_until.is_(None), IssueCard.leased_until < now),
            )
            .values(leased_until=lease)
        )
        if took_event.rowcount == 1 and took_issue.rowcount == 1:
            session.refresh(event)
            session.refresh(card)
            attempt = SyncAttempt(event_id=event.id, number=event.attempts, started_at=now)
            session.add(attempt)
            session.commit()
            return Job(event, card, attempt, lease)
        session.rollback()
        session.expire_all()


def finish(session: Session, job: Job, now: datetime, error: TrelloError | None) -> None:
    """Save the result and give up both leases in one transaction."""
    event, attempt = job.event, job.attempt
    if error is None:
        status = EventStatus(attempt.outcome)
        next_attempt_at = None
    elif error.retryable and event.attempts < MAX_ATTEMPTS:
        status = EventStatus.RETRYING
        next_attempt_at = now + wait_before_retry(event.attempts)
    else:
        status = EventStatus.NEEDS_ATTENTION
        next_attempt_at = None

    attempt.finished_at = now
    if error is not None:
        attempt.outcome = AttemptOutcome.FAILED
        attempt.error_code = error.code
        attempt.http_status = error.http_status

    saved = session.execute(
        update(WebhookEvent)
        # If our lease ran out and someone else took over, leave their work alone.
        .where(WebhookEvent.id == event.id, WebhookEvent.leased_until == job.lease)
        .values(
            status=status,
            next_attempt_at=next_attempt_at,
            leased_until=None,
            error_code=error.code if error else None,
            error_detail=error.detail if error else None,
        )
    )
    if saved.rowcount != 1:
        session.rollback()
        logger.warning("Event %s took longer than its lease", event.id)
        return
    if status == EventStatus.SYNCED:
        # The card now shows a newer version, so older unfinished events are moot.
        session.execute(
            update(WebhookEvent)
            .where(
                WebhookEvent.github_issue_id == event.github_issue_id,
                WebhookEvent.issue_updated_at < event.issue_updated_at,
                WebhookEvent.status.in_(
                    [EventStatus.QUEUED, EventStatus.RETRYING, EventStatus.NEEDS_ATTENTION]
                ),
            )
            .values(
                status=EventStatus.SKIPPED,
                next_attempt_at=None,
                error_code=None,
                error_detail=None,
            )
        )
    session.execute(
        update(IssueCard)
        .where(IssueCard.id == job.card.id, IssueCard.leased_until == job.lease)
        .values(leased_until=None)
    )
    session.commit()


def process_next(
    engine: Engine, trello: TrelloClient, clock: Callable[[], datetime] = utc_now
) -> bool:
    """Process one event. Returns False if nothing is due."""
    # expire_on_commit=False: otherwise reading a value after a commit would reopen a
    # transaction and hold it during the slow call to Trello.
    with Session(engine, expire_on_commit=False) as session:
        recover_interrupted(session, clock())
        job = claim_next(session, clock())
        if job is None:
            return False

        error: TrelloError | None = None
        try:
            job.attempt.outcome = sync_event(session, job.event, job.card, trello, clock())
        except TrelloError as failure:
            error = failure
            logger.warning("Event %s, attempt %s: %s", job.event.id, job.event.attempts, failure)
        except Exception:
            # A bug must not stop the worker or leave the event stuck.
            session.rollback()
            logger.exception("Event %s failed inside SyncDesk", job.event.id)
            error = TrelloError(ErrorCode.INTERNAL, retryable=True)
        finish(session, job, clock(), error)
        return True


class Worker:
    """Runs process_next in a background thread for as long as the API is up."""

    def __init__(self, engine: Engine, trello: TrelloClient) -> None:
        self._engine = engine
        self._trello = trello
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, name="syncdesk-worker", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        """Finish the current event, then stop."""
        self._stopping.set()
        self._thread.join(timeout=25)

    def _run(self) -> None:
        while not self._stopping.is_set():
            try:
                worked = process_next(self._engine, self._trello)
            except Exception:
                logger.exception("The worker could not reach the queue")
                worked = False
            if not worked:
                self._stopping.wait(IDLE_SECONDS)
        self._trello.close()


def start_worker(settings: Settings) -> Worker | None:
    if settings.demo_mode:
        reset_demo(get_engine(), utc_now())
        worker = Worker(get_engine(), demo_trello())
        worker.start()
        return worker
    if not settings.trello_is_configured:
        logger.warning("Trello is not set up in .env. Events are saved but not synced.")
        return None
    worker = Worker(get_engine(), TrelloClient(settings))
    worker.start()
    return worker
