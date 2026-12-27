import httpx2
import pytest
from fake_trello import SETTINGS, Fail, FakeTrello

from syncdesk.errors import EXPLANATIONS, ErrorCode
from syncdesk.trello import TrelloClient, TrelloError

FIELDS = {"name": "Made-up", "desc": "text", "idList": "todo"}


@pytest.mark.parametrize(
    ("failure", "code", "retryable", "may_have_worked"),
    [
        (Fail.CANNOT_CONNECT, ErrorCode.UNREACHABLE, True, False),
        (Fail.TIMEOUT_NOTHING_DONE, ErrorCode.TIMEOUT, True, True),
        (429, ErrorCode.RATE_LIMITED, True, False),
        (500, ErrorCode.TRELLO_DOWN, True, True),
        (503, ErrorCode.TRELLO_DOWN, True, True),
        (400, ErrorCode.REJECTED, False, False),
        (401, ErrorCode.BAD_CREDENTIALS, False, False),
        (403, ErrorCode.FORBIDDEN, False, False),
        (404, ErrorCode.NOT_FOUND, False, False),
    ],
)
def test_failures_are_sorted_into_retry_or_not(
    failure: Fail | int, code: ErrorCode, retryable: bool, may_have_worked: bool
) -> None:
    trello = FakeTrello()
    trello.failures = [failure]

    with pytest.raises(TrelloError) as caught:
        trello.client.create_card(FIELDS)

    assert caught.value.code == code
    assert caught.value.retryable is retryable
    assert caught.value.may_have_worked is may_have_worked


def test_the_key_and_token_are_sent_in_a_header_and_never_in_the_url() -> None:
    seen: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json={"id": "card-1"})

    TrelloClient(SETTINGS, transport=httpx2.MockTransport(handle)).create_card(FIELDS)

    assert seen[0].headers["Authorization"] == (
        'OAuth oauth_consumer_key="made-up-key", oauth_token="made-up-token"'
    )
    assert "made-up" not in str(seen[0].url)


@pytest.mark.parametrize("reply", [b"<html>", b"{}", b"[]"])
def test_a_strange_reply_to_create_counts_as_unclear(reply: bytes) -> None:
    transport = httpx2.MockTransport(lambda request: httpx2.Response(200, content=reply))

    with pytest.raises(TrelloError) as caught:
        TrelloClient(SETTINGS, transport=transport).create_card(FIELDS)

    assert caught.value.code == ErrorCode.UNEXPECTED_REPLY
    assert caught.value.may_have_worked


def test_every_error_has_a_plain_explanation() -> None:
    assert set(EXPLANATIONS) == set(ErrorCode)
