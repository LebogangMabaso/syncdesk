import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from syncdesk.auth import router as auth_router
from syncdesk.config import get_settings
from syncdesk.dashboard import router as dashboard_router
from syncdesk.db import get_session
from syncdesk.webhooks import router as webhooks_router
from syncdesk.worker import start_worker

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Run the background worker for as long as the API is up."""
    worker = start_worker(get_settings())
    yield
    if worker:
        await run_in_threadpool(worker.stop)


app = FastAPI(title="SyncDesk API", lifespan=lifespan)
app.include_router(webhooks_router)
app.include_router(auth_router)
app.include_router(dashboard_router)


class Health(BaseModel):
    status: str
    database: str


@app.get("/health")
def health(response: Response, session: Annotated[Session, Depends(get_session)]) -> Health:
    """Report whether the API is up and can reach its database."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        # Details go to the log only: they can include the database address.
        logger.exception("Health check could not reach the database")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Health(status="error", database="unavailable")
    return Health(status="ok", database="ok")
