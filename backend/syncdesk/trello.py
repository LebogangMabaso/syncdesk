"""The only module that talks to Trello."""

from typing import Any

import httpx2

from syncdesk.config import Settings
from syncdesk.errors import ErrorCode


class TrelloError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        *,
        retryable: bool,
        may_have_worked: bool = False,
        http_status: int | None = None,
        detail: str | None = None,
    ) -> None:
        super().__init__(f"{code} (HTTP {http_status})" if http_status else str(code))
        self.code = code
        self.retryable = retryable
        # True when Trello may have made the change even though we saw a failure.
        self.may_have_worked = may_have_worked
        self.http_status = http_status
        self.detail = detail


def error_from_response(response: httpx2.Response) -> TrelloError:
    status = response.status_code
    detail = response.text[:200]
    if status == 429:
        return TrelloError(
            ErrorCode.RATE_LIMITED, retryable=True, http_status=status, detail=detail
        )
    if status >= 500:
        return TrelloError(
            ErrorCode.TRELLO_DOWN,
            retryable=True,
            may_have_worked=True,
            http_status=status,
            detail=detail,
        )
    # Trying again cannot fix these. A person has to change something first.
    code = {
        401: ErrorCode.BAD_CREDENTIALS,
        403: ErrorCode.FORBIDDEN,
        404: ErrorCode.NOT_FOUND,
    }.get(status, ErrorCode.REJECTED)
    return TrelloError(code, retryable=False, http_status=status, detail=detail)


class TrelloClient:
    def __init__(self, settings: Settings, transport: httpx2.BaseTransport | None = None) -> None:
        self.board_id = settings.trello_board_id
        self.todo_list_id = settings.trello_todo_list_id
        self.done_list_id = settings.trello_done_list_id
        key = settings.trello_api_key.get_secret_value()
        token = settings.trello_token.get_secret_value()
        self._http = httpx2.Client(
            base_url=settings.trello_base_url,
            # A header, not ?key=...&token=..., because URLs end up in logs.
            headers={"Authorization": f'OAuth oauth_consumer_key="{key}", oauth_token="{token}"'},
            timeout=10,
            transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    def request(self, method: str, path: str, **options: Any) -> Any:
        try:
            response = self._http.request(method, path, **options)
        except (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.PoolTimeout) as error:
            # Never connected, so Trello cannot have done anything.
            raise TrelloError(ErrorCode.UNREACHABLE, retryable=True) from error
        except httpx2.TimeoutException as error:
            raise TrelloError(ErrorCode.TIMEOUT, retryable=True, may_have_worked=True) from error
        except httpx2.TransportError as error:
            raise TrelloError(
                ErrorCode.UNREACHABLE, retryable=True, may_have_worked=True
            ) from error

        if not response.is_success:
            raise error_from_response(response)
        try:
            return response.json()
        except ValueError as error:
            raise TrelloError(
                ErrorCode.UNEXPECTED_REPLY,
                retryable=True,
                may_have_worked=True,
                http_status=response.status_code,
            ) from error

    def create_card(self, fields: dict[str, str]) -> str:
        card = self.request("POST", "/cards", json=fields)
        if not isinstance(card, dict) or not isinstance(card.get("id"), str):
            raise TrelloError(ErrorCode.UNEXPECTED_REPLY, retryable=True, may_have_worked=True)
        return card["id"]

    def update_card(self, card_id: str, fields: dict[str, str]) -> None:
        self.request("PUT", f"/cards/{card_id}", json=fields)

    def find_card(self, marker: str) -> str | None:
        """Find a card by the marker on its last line, archived cards included."""
        cards = self.request("GET", f"/boards/{self.board_id}/cards/all", params={"fields": "desc"})
        # Only the last line counts. The text above it comes from the GitHub issue, so
        # anyone could type another issue's marker there.
        matches = [card["id"] for card in cards if card["desc"].rstrip().endswith("\n" + marker)]
        # Trello IDs start with the creation time, so the smallest is the oldest.
        return min(matches, default=None)
