"""An in-memory Trello that can be told to fail in specific ways."""

import json
from enum import StrEnum
from typing import Any

import httpx2

from syncdesk.config import Settings
from syncdesk.trello import TrelloClient

SETTINGS = Settings(
    trello_api_key="made-up-key",
    trello_token="made-up-token",
    trello_board_id="board",
    trello_todo_list_id="todo",
    trello_done_list_id="done",
)


class Fail(StrEnum):
    CANNOT_CONNECT = "cannot connect"
    TIMEOUT_NOTHING_DONE = "timeout, nothing done"
    TIMEOUT_AFTER_WORKING = "timeout, but the change was made"


class FakeTrello:
    def __init__(self) -> None:
        self.cards: dict[str, dict[str, Any]] = {}
        self.calls: list[str] = []
        # Used up one per request. None means "work normally", and a number means
        # "answer with this HTTP status".
        self.failures: list[Fail | int | None] = []
        self.client = TrelloClient(SETTINGS, transport=httpx2.MockTransport(self.handle))

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.calls.append(f"{request.method} {request.url.path.removeprefix('/1')}")
        failure = self.failures.pop(0) if self.failures else None
        if failure == Fail.CANNOT_CONNECT:
            raise httpx2.ConnectError("no route", request=request)
        if failure == Fail.TIMEOUT_NOTHING_DONE:
            raise httpx2.ReadTimeout("too slow", request=request)
        if isinstance(failure, int):
            return httpx2.Response(failure, text="made-up failure")
        response = self.answer(request)
        if failure == Fail.TIMEOUT_AFTER_WORKING:
            raise httpx2.ReadTimeout("too slow", request=request)
        return response

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path.removeprefix("/1")
        if request.method == "GET" and path == "/boards/board/cards/all":
            return httpx2.Response(200, json=list(self.cards.values()))
        if request.method == "POST" and path == "/cards":
            card = {"id": f"card-{len(self.cards) + 1:03}", **json.loads(request.content)}
            self.cards[card["id"]] = card
            return httpx2.Response(200, json=card)
        card_id = path.removeprefix("/cards/")
        if request.method == "PUT" and card_id in self.cards:
            self.cards[card_id].update(json.loads(request.content))
            return httpx2.Response(200, json=self.cards[card_id])
        return httpx2.Response(404, text="not found")

    @property
    def only_card(self) -> dict[str, Any]:
        assert len(self.cards) == 1
        return next(iter(self.cards.values()))
