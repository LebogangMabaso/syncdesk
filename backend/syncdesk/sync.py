"""The rules for turning one GitHub event into one Trello card."""

import logging
from datetime import datetime

from sqlalchemy.orm import Session

from syncdesk.errors import ErrorCode
from syncdesk.models import AttemptOutcome, IssueCard, WebhookEvent
from syncdesk.trello import TrelloClient, TrelloError

logger = logging.getLogger(__name__)

# GitHub allows longer issues than a Trello card can hold.
MAX_BODY_CHARACTERS = 8000


def marker_for(github_issue_id: int) -> str:
    return f"SyncDesk ID: github-issue-{github_issue_id}"


def card_fields(event: WebhookEvent, trello: TrelloClient) -> dict[str, str]:
    issue = event.payload["issue"]
    body = issue["body"] or ""
    if len(body) > MAX_BODY_CHARACTERS:
        body = body[:MAX_BODY_CHARACTERS] + "\n\n(Cut short. Read the rest on GitHub.)"
    return {
        "name": f"#{issue['number']} {issue['title']}",
        # The marker must stay on the last line. See TrelloClient.find_card.
        "desc": f"{body}\n\n{issue['html_url']}\n\n{marker_for(event.github_issue_id)}".lstrip(),
        "idList": trello.done_list_id if issue["state"] == "closed" else trello.todo_list_id,
    }


def is_outdated(event: WebhookEvent, card: IssueCard) -> bool:
    if card.last_applied_at is None or event.issue_updated_at > card.last_applied_at:
        return False
    if event.issue_updated_at < card.last_applied_at:
        return True
    # GitHub's times are only exact to the second. In a tie, closing or reopening wins.
    return card.last_applied_action in ("closed", "reopened") and event.action in (
        "opened",
        "edited",
    )


def sync_event(
    session: Session, event: WebhookEvent, card: IssueCard, trello: TrelloClient, now: datetime
) -> AttemptOutcome:
    """Bring the card up to date. Raises TrelloError if that did not work."""
    if is_outdated(event, card):
        return AttemptOutcome.SKIPPED

    fields = card_fields(event, trello)
    if card.trello_card_id is None and card.create_started_at is None:
        create_card(session, card, trello, fields, now)
    else:
        if card.trello_card_id is None:
            find_earlier_card(session, card, trello)
        if card.trello_card_id is None:
            create_card(session, card, trello, fields, now)
        else:
            # Sending the same update twice is harmless, so this needs no extra care.
            trello.update_card(card.trello_card_id, fields)

    card.last_applied_at = event.issue_updated_at
    card.last_applied_action = event.action
    return AttemptOutcome.SYNCED


def create_card(
    session: Session,
    card: IssueCard,
    trello: TrelloClient,
    fields: dict[str, str],
    now: datetime,
) -> None:
    # Write down the intention first. If we crash or time out after this line, the
    # next attempt knows a card may already exist.
    card.create_started_at = now
    card.create_confirmed = False
    session.commit()
    try:
        card.trello_card_id = trello.create_card(fields)
    except TrelloError as error:
        if not error.may_have_worked:
            card.create_started_at = None
            session.commit()
        raise
    session.commit()


def find_earlier_card(session: Session, card: IssueCard, trello: TrelloClient) -> None:
    """Link the card from an unclear request, if Trello has it."""
    found = trello.find_card(marker_for(card.github_issue_id))
    if found is None:
        if card.create_confirmed:
            return  # a person looked too, so the caller may create one
        # It may still appear, so look again later, but never create a second card.
        raise TrelloError(ErrorCode.CREATE_UNCLEAR, retryable=True)
    logger.info("Found the card from an earlier unclear request for %s", card.github_issue_id)
    card.trello_card_id = found
    session.commit()
