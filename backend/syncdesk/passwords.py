"""Turn a password into a hash that is slow to guess, and check one against it."""

import base64
import hashlib
import hmac
import secrets
import threading

# scrypt settings recommended by OWASP for about 16 MB of memory per check.
N, R, P = 2**14, 8, 5
# One check at a time, so many sign-ins at once cannot use up the memory.
_one_at_a_time = threading.Lock()


def _scrypt(password: str, salt: bytes) -> bytes:
    with _one_at_a_time:
        return hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, maxmem=64 * 1024 * 1024)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)  # different every time, so equal passwords look different
    parts = (salt, _scrypt(password, salt))
    return "scrypt:" + ":".join(base64.urlsafe_b64encode(part).decode() for part in parts)


def password_matches(password: str, stored: str) -> bool:
    _, salt, expected = stored.split(":")
    actual = _scrypt(password, base64.urlsafe_b64decode(salt))
    return hmac.compare_digest(actual, base64.urlsafe_b64decode(expected))
