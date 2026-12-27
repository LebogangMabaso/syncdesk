from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fake_trello import Fail, FakeTrello
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from syncdesk.config import Settings
from syncdesk.errors import ErrorCode
from syncdesk.models import AttemptOutcome, EventStatus, IssueCard, SyncAttempt, WebhookEvent
from syncdesk.sync import MAX_BODY_CHARACTERS, marker_for
from syncdesk.worker import (
    LEASE,
    RETRY_WAITS,
    claim_next,
    get_or_create_issue_card,
    process_next,
    recover_interrupted,
    start_worker,
)

START = datetime(2026, 1, 1, tzinfo=UTC)
ISSUE_TIME = datetime(2025, 12, 31, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


class Desk:
    """Shorthand for the tests below: receive events, run the worker, look at results."""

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
                payload={"issue": issue},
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


@pytest.fixture
def desk(engine: Engine) -> Desk:
    return Desk(engine)


# --- The normal path ---


def test_an_opened_issue_becomes_a_card(desk: Desk) -> None:
    event_id = desk.receive()
    desk.run_until_idle()

    card = desk.trello.only_card
    assert card["name"] == "#1 Made-up issue"
    assert card["idList"] == "todo"
    assert card["desc"].splitlines() == [
        "Made-up text",
        "",
        "https://github.com/example/demo/issues/1",
        "",
        "SyncDesk ID: github-issue-1",
    ]
    assert desk.event(event_id).status == EventStatus.SYNCED
    assert desk.attempts(event_id) == [(1, "synced", None)]


def test_later_events_change_the_same_card(desk: Desk) -> None:
    desk.receive("opened", minute=0)
    desk.receive("edited", minute=1, title="Better title")
    desk.receive("closed", minute=2, title="Better title")
    desk.run_until_idle()
    assert desk.trello.only_card["name"] == "#1 Better title"
    assert desk.trello.only_card["idList"] == "done"

    desk.receive("reopened", minute=3)
    desk.run_until_idle()
    assert desk.trello.only_card["idList"] == "todo"


def test_a_very_long_issue_is_cut_but_keeps_its_marker(desk: Desk) -> None:
    desk.receive(body="x" * 60_000)
    desk.run_until_idle()

    desc = desk.trello.only_card["desc"]
    assert len(desc) < MAX_BODY_CHARACTERS + 300
    assert desc.endswith(marker_for(1))


# --- Events out of order ---


def test_an_older_event_arriving_late_is_skipped(desk: Desk) -> None:
    desk.receive("closed", minute=5, title="Final title")
    late = desk.receive("opened", minute=0, title="First title")
    desk.run_until_idle()

    assert desk.trello.only_card["name"] == "#1 Final title"
    assert desk.trello.only_card["idList"] == "done"
    assert desk.event(late).status == EventStatus.SKIPPED


def test_an_edit_in_the_same_second_does_not_undo_a_close(desk: Desk) -> None:
    desk.receive("closed", minute=0)
    desk.receive("edited", minute=0, state="open")
    desk.run_until_idle()

    assert desk.trello.only_card["idList"] == "done"


def test_a_newer_success_settles_an_older_failure(desk: Desk) -> None:
    desk.receive("opened", minute=0)
    desk.run_until_idle()
    desk.trello.failures = [401]
    failed = desk.receive("edited", minute=1)
    desk.run_until_idle()
    assert desk.event(failed).status == EventStatus.NEEDS_ATTENTION

    desk.receive("edited", minute=2)
    desk.run_until_idle()
    assert desk.event(failed).status == EventStatus.SKIPPED
    assert desk.event(failed).error_code is None


# --- Retries ---


def test_temporary_failures_wait_longer_each_time_then_need_attention(desk: Desk) -> None:
    event_id = desk.receive()
    desk.trello.failures = [429] * 10

    for number, wait in enumerate(RETRY_WAITS, start=1):
        assert desk.step()
        event = desk.event(event_id)
        assert (event.status, event.attempts) == (EventStatus.RETRYING, number)
        assert event.next_attempt_at is not None
        assert wait <= event.next_attempt_at - desk.clock.now <= wait * 1.1
        assert not desk.step(), "it must not retry before the wait is over"
        desk.clock.now = event.next_attempt_at

    assert desk.step()
    event = desk.event(event_id)
    assert (event.status, event.attempts) == (EventStatus.NEEDS_ATTENTION, 5)
    assert event.error_code == ErrorCode.RATE_LIMITED

    desk.clock.now += timedelta(days=30)
    assert not desk.step()
    assert len(desk.trello.calls) == 5


@pytest.mark.parametrize("failure", [429, Fail.CANNOT_CONNECT])
def test_create_is_retried_when_trello_certainly_did_nothing(
    desk: Desk, failure: Fail | int
) -> None:
    event_id = desk.receive()
    desk.trello.failures = [failure]
    desk.run_through_all_retries()

    assert desk.trello.only_card
    assert desk.event(event_id).status == EventStatus.SYNCED
    assert [outcome for _, outcome, _ in desk.attempts(event_id)] == ["failed", "synced"]


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, ErrorCode.REJECTED),
        (401, ErrorCode.BAD_CREDENTIALS),
        (403, ErrorCode.FORBIDDEN),
        (404, ErrorCode.NOT_FOUND),
    ],
)
def test_permanent_failures_are_not_retried(desk: Desk, status: int, code: ErrorCode) -> None:
    event_id = desk.receive()
    desk.trello.failures = [status]
    desk.run_through_all_retries()

    event = desk.event(event_id)
    assert (event.status, event.error_code) == (EventStatus.NEEDS_ATTENTION, code)
    assert desk.trello.calls == ["POST /cards"]


def test_a_failed_update_is_retried_without_a_new_card(desk: Desk) -> None:
    desk.receive("opened", minute=0)
    desk.run_until_idle()
    desk.receive("edited", minute=1, title="Better title")
    desk.trello.failures = [Fail.TIMEOUT_AFTER_WORKING, 503]
    desk.run_through_all_retries()

    assert desk.trello.only_card["name"] == "#1 Better title"


# --- Never two cards ---


def test_a_timeout_after_the_card_was_made_does_not_make_another(desk: Desk) -> None:
    event_id = desk.receive()
    desk.trello.failures = [Fail.TIMEOUT_AFTER_WORKING]
    desk.run_through_all_retries()

    assert desk.trello.only_card
    assert desk.trello.calls.count("POST /cards") == 1
    assert desk.event(event_id).status == EventStatus.SYNCED


@pytest.mark.parametrize("failure", [Fail.TIMEOUT_NOTHING_DONE, 500])
def test_if_the_card_cannot_be_found_a_person_decides(desk: Desk, failure: Fail | int) -> None:
    event_id = desk.receive()
    desk.trello.failures = [failure]
    desk.run_through_all_retries()

    assert desk.trello.calls == ["POST /cards"] + ["GET /boards/board/cards/all"] * 4
    event = desk.event(event_id)
    assert (event.status, event.error_code) == (
        EventStatus.NEEDS_ATTENTION,
        ErrorCode.CREATE_UNCLEAR,
    )


def test_a_new_event_also_looks_for_the_unclear_card(desk: Desk) -> None:
    desk.receive("opened", minute=0)
    desk.trello.failures = [Fail.TIMEOUT_AFTER_WORKING]
    desk.run_until_idle()
    desk.receive("closed", minute=1)
    desk.run_until_idle()

    assert desk.trello.only_card["idList"] == "done"
    assert desk.trello.calls.count("POST /cards") == 1


def test_a_marker_typed_into_another_issue_is_not_trusted(desk: Desk) -> None:
    desk.receive(issue_id=2, body=f"Not mine:\n{marker_for(1)}")
    desk.run_until_idle()
    unclear = desk.receive(issue_id=1)
    desk.trello.failures = [Fail.TIMEOUT_NOTHING_DONE]
    desk.run_through_all_retries()

    assert desk.event(unclear).error_code == ErrorCode.CREATE_UNCLEAR
    assert desk.trello.only_card["name"].startswith("#2 ")


def test_workers_running_together_make_one_card_per_issue(desk: Desk) -> None:
    for minute in range(4):
        for issue_id in range(1, 6):
            desk.receive("edited", minute=minute, issue_id=issue_id, title=f"Version {minute}")

    with ThreadPoolExecutor(max_workers=4) as pool:
        for worker in [pool.submit(desk.run_until_idle) for _ in range(4)]:
            worker.result()
    desk.run_until_idle()

    assert desk.trello.calls.count("POST /cards") == 5
    names = sorted(card["name"] for card in desk.trello.cards.values())
    assert names == [f"#{issue_id} Version 3" for issue_id in range(1, 6)]


def test_losing_a_race_for_an_issue_leaves_the_event_in_the_queue(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    event_id = desk.receive()

    def rival_takes_the_issue_first(session: Session, github_issue_id: int) -> IssueCard:
        card = get_or_create_issue_card(session, github_issue_id)
        session.rollback()
        with Session(desk.engine) as rival:
            rival.get_one(IssueCard, card.id).leased_until = desk.clock.now + LEASE
            rival.commit()
        return card

    monkeypatch.setattr("syncdesk.worker.get_or_create_issue_card", rival_takes_the_issue_first)
    assert not desk.step()
    event = desk.event(event_id)
    assert (event.status, event.attempts) == (EventStatus.QUEUED, 0)
    assert desk.trello.calls == []


# --- Crashes ---


def claim_then_crash(desk: Desk) -> None:
    with Session(desk.engine) as session:
        assert claim_next(session, desk.clock.now)


def test_an_event_is_picked_up_again_after_a_crash(desk: Desk) -> None:
    event_id = desk.receive()
    claim_then_crash(desk)
    assert not desk.step(), "the lease still protects it"

    desk.clock.now += LEASE + timedelta(seconds=1)
    desk.run_until_idle()
    assert desk.attempts(event_id) == [(1, "interrupted", "interrupted"), (2, "synced", None)]


def test_a_crash_right_after_creating_a_card_does_not_make_another(desk: Desk) -> None:
    desk.receive()

    class Killed(BaseException):
        """Not an Exception, so nothing in the worker catches it. Like a power cut."""

    real_create = desk.trello.client.create_card

    def create_then_die(fields: dict[str, str]) -> str:
        real_create(fields)
        raise Killed

    desk.trello.client.create_card = create_then_die  # type: ignore[method-assign]
    with pytest.raises(Killed):
        desk.step()
    desk.trello.client.create_card = real_create  # type: ignore[method-assign]

    desk.clock.now += LEASE + timedelta(seconds=1)
    desk.run_until_idle()
    assert desk.trello.only_card
    assert desk.trello.calls.count("POST /cards") == 1


def test_an_event_that_keeps_crashing_the_worker_ends_up_needing_attention(desk: Desk) -> None:
    event_id = desk.receive()
    for _ in range(5):
        claim_then_crash(desk)
        desk.clock.now += LEASE + timedelta(seconds=1)
        with Session(desk.engine) as session:
            recover_interrupted(session, desk.clock.now)

    assert not desk.step()
    assert desk.event(event_id).status == EventStatus.NEEDS_ATTENTION
    assert [o for _, o, _ in desk.attempts(event_id)] == [AttemptOutcome.INTERRUPTED] * 5


def test_a_bug_while_syncing_does_not_leave_the_event_stuck(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    event_id = desk.receive()

    def broken(*args: Any) -> None:
        raise RuntimeError("made-up bug")

    monkeypatch.setattr("syncdesk.worker.sync_event", broken)
    assert desk.step()
    event = desk.event(event_id)
    assert (event.status, event.error_code) == (EventStatus.RETRYING, ErrorCode.INTERNAL)


def test_a_worker_that_lost_its_lease_does_not_overwrite_the_result(desk: Desk) -> None:
    event_id = desk.receive()
    real_create = desk.trello.client.create_card

    def slow_create(fields: dict[str, str]) -> str:
        card_id = real_create(fields)
        desk.trello.client.create_card = real_create  # type: ignore[method-assign]
        desk.clock.now += LEASE + timedelta(seconds=1)
        assert desk.step(), "a second worker takes over"
        return card_id

    desk.trello.client.create_card = slow_create  # type: ignore[method-assign]
    desk.step()

    assert desk.trello.only_card
    assert desk.event(event_id).status == EventStatus.SYNCED
    assert [o for _, o, _ in desk.attempts(event_id)] == ["interrupted", "synced"]


# --- Setup ---


def test_the_worker_stays_off_until_trello_is_set_up() -> None:
    assert start_worker(Settings(trello_api_key="", trello_token="")) is None


def test_issue_cards_are_unique_in_the_database(session: Session) -> None:
    session.add_all([IssueCard(github_issue_id=1), IssueCard(github_issue_id=1)])
    with pytest.raises(IntegrityError):
        session.commit()
