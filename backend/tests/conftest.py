import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

# Set before the app reads its settings, so a developer's real Trello keys in .env
# can never be used by a test.
for name in ("TRELLO_API_KEY", "TRELLO_TOKEN"):
    os.environ[name] = ""
os.environ["DEMO_MODE"] = "false"

from desk import Desk  # noqa: E402

from syncdesk.auth import failure_limit, start_session  # noqa: E402
from syncdesk.db import get_engine, get_session  # noqa: E402
from syncdesk.main import app  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def alembic_config(tmp_path: Path) -> Config:
    """SQLite by default. CI also sets TEST_DATABASE_URL to run on PostgreSQL."""
    config = Config(BACKEND / "alembic.ini")
    config.attributes["database_url"] = (
        os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}"
    )
    return config


@pytest.fixture
def engine(alembic_config: Config) -> Iterator[Engine]:
    """A database built by the real migrations, so the tests check those too."""
    command.upgrade(alembic_config, "head")
    engine = create_engine(alembic_config.attributes["database_url"])
    yield engine
    engine.dispose()
    command.downgrade(alembic_config, "base")


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(engine: Engine) -> Iterator[TestClient]:
    def override() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    app.dependency_overrides[get_engine] = lambda: engine
    failure_limit.failures.clear()
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def desk(engine: Engine) -> Desk:
    return Desk(engine)


@pytest.fixture
def signed_in(client: TestClient, session: Session) -> TestClient:
    client.headers["Authorization"] = f"Bearer {start_session(session).token}"
    return client
