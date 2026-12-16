"""Password hashing with scrypt (standard library). Plain passwords are never stored."""

import base64
import hashlib
import hmac
import secrets

N, R, P = 2**14, 8, 1


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, N, R, P)
    return f"scrypt${N}${R}${P}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


# Used when the user does not exist, so the answer takes the same time either way
_DUMMY = hash_password(secrets.token_urlsafe(16))


def verify_password(password: str, stored: str | None) -> bool:
    _, n, r, p, salt, digest = (stored or _DUMMY).split("$")
    ok = hmac.compare_digest(_scrypt(password, base64.b64decode(salt), int(n), int(r), int(p)),
                             base64.b64decode(digest))
    return ok and stored is not None
