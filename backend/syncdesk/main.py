import logging
from typing import Annotated

from fastapi import Depends, FastAPI, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from syncdesk.db import get_session
from syncdesk.webhooks import router as webhooks_router

logger = logging.getLogger(__name__)

app = FastAPI(title="SyncDesk API")
app.include_router(webhooks_router)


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
