from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from syncdesk.auth import hash_token
from syncdesk.config import Settings, get_settings
from syncdesk.main import app
from syncdesk.models import LoginSession
from syncdesk.passwords import hash_password, password_matches
from syncdesk.set_password import save_hash

PASSWORD = "made-up long password"
HASH = hash_password(PASSWORD)


@pytest.fixture(autouse=True)
def password_is_set(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(dashboard_password_hash=HASH)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


CALLS: list[Callable[[TestClient, dict[str, str]], int]] = [
    lambda client, headers: client.get("/api/events", headers=headers).status_code,
    lambda client, headers: client.get("/api/events/1", headers=headers).status_code,
    lambda client, headers: (
        client.post("/api/events/1/retry", json={}, headers=headers).status_code
    ),
    lambda client, headers: client.delete("/api/session", headers=headers).status_code,
]


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("headers", [{}, bearer(""), bearer("guess"), {"Authorization": "Basic x"}])
def test_nothing_works_without_signing_in(
    client: TestClient, call: Callable[..., int], headers: dict[str, str]
) -> None:
    assert call(client, headers) == 401


def test_every_api_route_is_protected_or_known_to_be_public() -> None:
    # Fails when someone adds a route and forgets to protect it.
    client = TestClient(app)
    public = {
        ("get", "/health"),
        ("post", "/webhooks/github"),  # protected by GitHub's signature instead
        ("get", "/api/options"),
        ("post", "/api/session"),
        ("post", "/api/demo-session"),
    }
    routes = {
        (method, path)
        for path, methods in client.get("/openapi.json").json()["paths"].items()
        for method in methods
    }
    assert public < routes
    for method, path in routes - public:
        response = client.request(method, path.replace("{event_id}", "1"), json={})
        assert response.status_code == 401, (method, path)


def test_sign_in_use_and_sign_out(client: TestClient, session: Session) -> None:
    response = client.post("/api/session", json={"password": PASSWORD})
    assert response.status_code == 201
    token = response.json()["token"]
    assert client.get("/api/events", headers=bearer(token)).status_code == 200
    # The database must not hold anything that works as a token.
    assert session.query(LoginSession).one().token_hash == hash_token(token) != token

    assert client.delete("/api/session", headers=bearer(token)).status_code == 204
    assert client.get("/api/events", headers=bearer(token)).status_code == 401


def test_an_old_session_stops_working(client: TestClient, session: Session) -> None:
    past = datetime.now(UTC) - timedelta(seconds=1)
    session.add(LoginSession(token_hash=hash_token("old"), expires_at=past))
    session.commit()
    assert client.get("/api/events", headers=bearer("old")).status_code == 401


def test_too_many_wrong_passwords_are_slowed_down(client: TestClient) -> None:
    answers = [
        client.post("/api/session", json={"password": "wrong"}).status_code for _ in range(11)
    ]
    assert answers == [401] * 10 + [429]
    assert client.post("/api/session", json={"password": PASSWORD}).status_code == 429


def test_no_password_set_means_nobody_can_sign_in(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(dashboard_password_hash="")
    assert client.post("/api/session", json={"password": ""}).status_code == 503


def test_the_demo_door_is_closed_outside_demo_mode(client: TestClient) -> None:
    assert client.get("/api/options").json() == {"demo": False}
    assert client.post("/api/demo-session").status_code == 404


def test_password_hashes() -> None:
    assert password_matches(PASSWORD, HASH)
    assert not password_matches(PASSWORD + " ", HASH)
    assert PASSWORD not in HASH
    assert hash_password(PASSWORD) != HASH, "each hash has its own salt"


def test_saving_the_hash_changes_only_its_own_line(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("A=1\nDASHBOARD_PASSWORD_HASH=old\nB=2\n")
    save_hash(env_file, HASH)
    assert env_file.read_text() == f"A=1\nDASHBOARD_PASSWORD_HASH={HASH}\nB=2\n"
    assert Settings(_env_file=env_file).dashboard_password_hash.get_secret_value() == HASH

    env_file.write_text("A=1\n")
    save_hash(env_file, HASH)
    assert Settings(_env_file=env_file).dashboard_password_hash.get_secret_value() == HASH
