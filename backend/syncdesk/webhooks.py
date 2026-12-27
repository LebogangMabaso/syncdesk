"""Receive GitHub webhooks: check the signature, store the event, answer quickly.

Nothing here talks to Trello. GitHub gives up on a delivery after 10 seconds, so
the slow work happens later, from the webhook_events table.
"""

import hashlib
import hmac
import logging
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from syncdesk.config import Settings, get_settings
from syncdesk.db import get_session
from syncdesk.models import WebhookEvent

logger = logging.getLogger(__name__)

router = APIRouter()

MAX_BODY_BYTES = 1024 * 1024
HANDLED_ACTIONS = {"opened", "edited", "closed", "reopened"}


class Action(BaseModel):
    action: str


class Issue(BaseModel):
    id: int
    number: int
    title: str
    body: str | None = None
    html_url: str
    state: str
    updated_at: AwareDatetime


class Repository(BaseModel):
    full_name: str


class IssuePayload(BaseModel):
    """The only fields we keep. Everything else GitHub sends is dropped."""

    issue: Issue
    repository: Repository


class Outcome(StrEnum):
    QUEUED = "queued"
    DUPLICATE = "duplicate"
    IGNORED = "ignored"


class Receipt(BaseModel):
    result: Outcome


def signature_is_valid(secret: str, body: bytes, header: str) -> bool:
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    # compare_digest takes the same time wherever the first difference is, so an
    # attacker cannot guess the signature one character at a time.
    return hmac.compare_digest(expected.encode(), header.encode())


async def verified_body(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    x_hub_signature_256: Annotated[str, Header()] = "",
) -> bytes:
    """Return the raw body, but only if GitHub signed it with our secret."""
    secret = settings.github_webhook_secret.get_secret_value()
    if settings.demo_mode:
        raise HTTPException(503, "The demo does not accept webhooks")
    if not secret:
        # Without a secret anyone could compute a valid signature, so refuse.
        logger.error("GITHUB_WEBHOOK_SECRET is not set: refusing webhooks")
        raise HTTPException(503, "Webhooks are not configured")

    # Count while reading: a sender can leave out or lie about Content-Length.
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            raise HTTPException(413, "Payload too large")

    # The signature covers the exact bytes sent, so check it before parsing.
    if not signature_is_valid(secret, bytes(body), x_hub_signature_256):
        raise HTTPException(401, "Invalid signature")
    return bytes(body)


def already_stored(session: Session, delivery_id: str) -> bool:
    query = select(WebhookEvent.id).where(WebhookEvent.delivery_id == delivery_id)
    return session.scalar(query) is not None


# A plain def, so FastAPI runs the blocking database work in a thread.
@router.post("/webhooks/github", status_code=202)
def receive_github_webhook(
    body: Annotated[bytes, Depends(verified_body)],
    session: Annotated[Session, Depends(get_session)],
    x_github_event: Annotated[str, Header()],
    x_github_delivery: Annotated[str, Header(min_length=1, max_length=64)],
) -> Receipt:
    if x_github_event != "issues":  # includes the "ping" sent when a webhook is created
        return Receipt(result=Outcome.IGNORED)

    try:
        action = Action.model_validate_json(body).action
        if action not in HANDLED_ACTIONS:
            return Receipt(result=Outcome.IGNORED)
        payload = IssuePayload.model_validate_json(body)
    except ValidationError as error:
        # Log which fields were wrong, never their contents.
        fields = [".".join(map(str, e["loc"])) for e in error.errors()]
        logger.warning("Delivery %s has an unexpected shape: %s", x_github_delivery, fields)
        raise HTTPException(422, "Unexpected payload") from None

    session.add(
        WebhookEvent(
            delivery_id=x_github_delivery,
            action=action,
            github_issue_id=payload.issue.id,
            issue_updated_at=payload.issue.updated_at,
            payload=payload.model_dump(mode="json"),
        )
    )
    try:
        session.commit()
    except IntegrityError:
        # Insert first and let the unique constraint decide. Checking first would
        # let two copies arriving together both pass the check.
        session.rollback()
        if not already_stored(session, x_github_delivery):
            raise
        return Receipt(result=Outcome.DUPLICATE)
    return Receipt(result=Outcome.QUEUED)
