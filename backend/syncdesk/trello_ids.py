"""Print the board and list IDs that .env needs: uv run python -m syncdesk.trello_ids"""

import sys

from syncdesk.config import get_settings
from syncdesk.errors import EXPLANATIONS
from syncdesk.trello import TrelloClient, TrelloError


def main() -> int:
    settings = get_settings()
    if not (
        settings.trello_api_key.get_secret_value() and settings.trello_token.get_secret_value()
    ):
        print("Fill in TRELLO_API_KEY and TRELLO_TOKEN in .env first.")
        return 1
    trello = TrelloClient(settings)
    try:
        boards = trello.request(
            "GET",
            "/members/me/boards",
            params={"filter": "open", "fields": "name", "lists": "open"},
        )
    except TrelloError as error:
        explanation = EXPLANATIONS[error.code]
        print(f"{explanation.what_happened} {explanation.what_to_do}")
        return 1
    finally:
        trello.close()
    for board in boards:
        print(f"Board: {board['name']}  {board['id']}")
        for trello_list in board["lists"]:
            print(f"  List: {trello_list['name']}  {trello_list['id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
