"""Choose the dashboard password: uv run python -m syncdesk.set_password"""

import re
import sys
from getpass import getpass
from pathlib import Path

from syncdesk.config import REPO_ROOT
from syncdesk.passwords import hash_password

MIN_LENGTH = 12
NAME = "DASHBOARD_PASSWORD_HASH"


def save_hash(env_file: Path, password_hash: str) -> None:
    text = env_file.read_text()
    line = f"{NAME}={password_hash}"
    text, replaced = re.subn(rf"(?m)^{NAME}=.*$", line, text)
    if not replaced:
        text = text.rstrip("\n") + f"\n\n# Made by syncdesk.set_password\n{line}\n"
    env_file.write_text(text)


def main() -> int:
    env_file = REPO_ROOT / ".env"
    if not env_file.exists():
        print("Copy .env.example to .env first.")
        return 1
    # getpass shows nothing while you type.
    password = getpass(f"New password (at least {MIN_LENGTH} characters, nothing will show): ")
    if len(password) < MIN_LENGTH:
        print("Too short. Nothing was changed.")
        return 1
    if getpass("Type it again: ") != password:
        print("Those did not match. Nothing was changed.")
        return 1
    save_hash(env_file, hash_password(password))
    print("Saved to .env. Restart the API to use it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
