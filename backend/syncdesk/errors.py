"""Every way a sync can fail, with words a person can act on."""

from dataclasses import dataclass
from enum import StrEnum


class ErrorCode(StrEnum):
    UNREACHABLE = "unreachable"
    TIMEOUT = "timeout"
    RATE_LIMITED = "rate_limited"
    TRELLO_DOWN = "trello_down"
    UNEXPECTED_REPLY = "unexpected_reply"
    INTERRUPTED = "interrupted"
    INTERNAL = "internal"
    CREATE_UNCLEAR = "create_unclear"
    BAD_CREDENTIALS = "bad_credentials"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    REJECTED = "rejected"


@dataclass(frozen=True)
class Explanation:
    what_happened: str
    what_to_do: str


EXPLANATIONS: dict[ErrorCode, Explanation] = {
    ErrorCode.UNREACHABLE: Explanation(
        "SyncDesk could not connect to Trello.",
        "Check the internet connection and Trello's status page, then retry.",
    ),
    ErrorCode.TIMEOUT: Explanation(
        "Trello took too long to answer.",
        "Check Trello's status page, then retry.",
    ),
    ErrorCode.RATE_LIMITED: Explanation(
        "Trello asked SyncDesk to slow down.",
        "Wait a few minutes, then retry.",
    ),
    ErrorCode.TRELLO_DOWN: Explanation(
        "Trello had a problem on its side.",
        "Check Trello's status page, then retry.",
    ),
    ErrorCode.UNEXPECTED_REPLY: Explanation(
        "Trello sent an answer SyncDesk did not understand.",
        "Retry. If it keeps happening, check the API log.",
    ),
    ErrorCode.INTERRUPTED: Explanation(
        "SyncDesk stopped while working on this event.",
        "Retry. If it keeps happening, check why the API is restarting.",
    ),
    ErrorCode.INTERNAL: Explanation(
        "Something went wrong inside SyncDesk.",
        "Check the API log for the full error, then retry.",
    ),
    ErrorCode.CREATE_UNCLEAR: Explanation(
        "Trello did not confirm whether it created the card, and SyncDesk cannot find it.",
        "Look for the card on the Trello board. SyncDesk stopped to avoid making a second one.",
    ),
    ErrorCode.BAD_CREDENTIALS: Explanation(
        "Trello did not accept the API key or token.",
        "Check TRELLO_API_KEY and TRELLO_TOKEN in .env, restart the API, then retry.",
    ),
    ErrorCode.FORBIDDEN: Explanation(
        "The Trello account is not allowed to make this change.",
        "Check that the account can edit the board, then retry.",
    ),
    ErrorCode.NOT_FOUND: Explanation(
        "Trello could not find the card, list or board.",
        "Check whether the card was deleted, and check the board and list IDs in .env.",
    ),
    ErrorCode.REJECTED: Explanation(
        "Trello refused the request because something in it was not valid.",
        "Check the board and list IDs in .env, then the API log.",
    ),
}
