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


def _parse(stored: str) -> tuple[int, int, int, bytes, bytes]:
    kind, n, r, p, salt, digest = stored.split("$")
    if kind != "scrypt":
        raise ValueError(kind)
    return int(n), int(r), int(p), base64.b64decode(salt), base64.b64decode(digest)


def verify_password(password: str, stored: str | None) -> bool:
    try:
        n, r, p, salt, digest = _parse(stored or "")
        real = stored is not None
    except ValueError:
        # Missing user or a hash in another format: same work, same answer as a wrong password
        n, r, p, salt, digest = _parse(_DUMMY)
        real = False
    ok = hmac.compare_digest(_scrypt(password, salt, n, r, p), digest)
    return ok and real
