"""Sign in, sign out, and the check that protects the dashboard."""

import hashlib
import secrets
import threading
import time
from collections import deque
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from syncdesk.config import Settings, get_settings
from syncdesk.db import get_engine, get_session
from syncdesk.demo import reset_demo_if_old
from syncdesk.models import LoginSession
from syncdesk.passwords import password_matches

router = APIRouter(prefix="/api")

SESSION_LENGTH = timedelta(hours=12)

DbSession = Annotated[Session, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]
Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


class FailureLimit:
    """Refuse sign-ins for a while after too many wrong passwords.

    It counts everyone together, because there is only one account to guess.
    """

    def __init__(self, most: int = 10, seconds: float = 60) -> None:
        self.most = most
        self.seconds = seconds
        self.failures: deque[float] = deque()
        self._lock = threading.Lock()

    def reached(self) -> bool:
        with self._lock:
            while self.failures and self.failures[0] < time.monotonic() - self.seconds:
                self.failures.popleft()
            return len(self.failures) >= self.most

    def add(self) -> None:
        with self._lock:
            self.failures.append(time.monotonic())


failure_limit = FailureLimit()


class Options(BaseModel):
    demo: bool


class SignIn(BaseModel):
    password: str = Field(max_length=1000)


class NewSession(BaseModel):
    token: str
    max_age_seconds: int


def hash_token(token: str) -> str:
    # The token is long and random, so a fast hash is enough. Passwords need a slow one.
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(session: Session) -> NewSession:
    now = datetime.now(UTC)
    session.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    token = secrets.token_urlsafe(32)
    session.add(LoginSession(token_hash=hash_token(token), expires_at=now + SESSION_LENGTH))
    session.commit()
    return NewSession(token=token, max_age_seconds=int(SESSION_LENGTH.total_seconds()))


def require_session(session: DbSession, bearer: Bearer) -> LoginSession:
    """Refuse the request unless it carries the token of a session that has not expired."""
    if bearer:
        found = session.scalar(
            select(LoginSession).where(
                LoginSession.token_hash == hash_token(bearer.credentials),
                LoginSession.expires_at > datetime.now(UTC),
            )
        )
        if found:
            return found
    raise HTTPException(401, "Sign in first")


@router.get("/options")
def get_options(settings: AppSettings) -> Options:
    """What the sign-in page needs to know before anyone has signed in."""
    return Options(demo=settings.demo_mode)


@router.post("/session", status_code=201)
def sign_in(session: DbSession, settings: AppSettings, body: SignIn) -> NewSession:
    stored = settings.dashboard_password_hash.get_secret_value()
    if not stored or settings.demo_mode:
        raise HTTPException(503, "Password sign-in is not set up")
    if failure_limit.reached():
        raise HTTPException(429, "Too many wrong passwords")
    if not password_matches(body.password, stored):
        failure_limit.add()
        raise HTTPException(401, "Wrong password")
    return start_session(session)


@router.post("/demo-session", status_code=201)
def sign_in_to_demo(
    session: DbSession, settings: AppSettings, engine: Annotated[Engine, Depends(get_engine)]
) -> NewSession:
    if not settings.demo_mode:
        raise HTTPException(404, "Not a demo")
    reset_demo_if_old(engine, datetime.now(UTC))
    return start_session(session)


@router.delete("/session", status_code=204)
def sign_out(
    session: DbSession, current: Annotated[LoginSession, Depends(require_session)]
) -> None:
    session.delete(current)
    session.commit()
