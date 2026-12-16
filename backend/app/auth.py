"""Login, logout and the current_user dependency that guards every data route.

Sessions live in the database: the cookie holds a random token and the table only its SHA-256,
so logging out or deactivating a user cuts access at once.
"""

import hashlib
import secrets
import threading
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.data_source import get_source
from app.passwords import verify_password

COOKIE = "session"
SESSION_SECONDS = 8 * 3600  # one shift
MAX_FAILED_LOGINS = 5  # per username, within LOCK_WINDOW; then that username waits LOCK_WINDOW
LOCK_WINDOW = timedelta(minutes=15)
# Attempts on the same username run one at a time, so a burst cannot all read "4 failures" at once.
# shortcut: these locks live in this process, so they only hold with a single uvicorn worker;
# with several workers, do the count and the write in one database transaction (advisory lock).
_LOGIN_LOCKS = [threading.Lock() for _ in range(64)]

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Bounded so a huge body cannot make scrypt work for nothing
    username: Annotated[str, StringConstraints(max_length=256)]
    password: Annotated[str, StringConstraints(max_length=256)]


class User(BaseModel):
    id: int
    username: str
    first_name: str
    last_name: str
    is_admin: bool


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(request: Request, source=Depends(get_source)) -> dict:
    token = request.cookies.get(COOKIE)
    user = source.session_user(hash_token(token)) if token else None
    if user is None:
        raise HTTPException(401, detail={"code": "not_authenticated",
                                         "message": "Inicia sesión para continuar."})
    return user


def require_admin(user=Depends(current_user)) -> dict:
    if not user["is_admin"]:
        raise HTTPException(403, detail={"code": "forbidden", "message": "No tienes permiso para esta acción."})
    return user


@router.post("/login", response_model=User)
def login(credentials: Credentials, request: Request, response: Response, source=Depends(get_source)):
    with _LOGIN_LOCKS[hash(credentials.username) % len(_LOGIN_LOCKS)]:
        # Checked before the password, for existing and unknown usernames alike
        since = datetime.now(timezone.utc) - LOCK_WINDOW
        if source.failed_logins_since(credentials.username, since) >= MAX_FAILED_LOGINS:
            source.log(credentials.username, "auth.login_blocked", "user")  # not a failure: the lock does not grow
            raise HTTPException(429, detail={"code": "too_many_attempts", "message":
                                             "Demasiados intentos fallidos. Espera 15 minutos y vuelve a probar."})
        user = source.find_user(credentials.username)
        # Always run scrypt, so a missing user answers as slowly as a wrong password
        valid = verify_password(credentials.password, user["password_hash"] if user else None)
        if not (valid and user["active"]):
            source.log(credentials.username, "auth.login_failed", "user")
            raise HTTPException(401, detail={"code": "invalid_credentials",
                                             "message": "Usuario o contraseña incorrectos."})
        old = request.cookies.get(COOKIE)
        if old:  # a new login replaces the session this browser already had
            source.delete_session(hash_token(old))
        token = secrets.token_urlsafe(32)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=SESSION_SECONDS)
        source.create_session(user["id"], hash_token(token), expires_at)
        source.log(user["username"], "auth.login", "user", user["id"])
        response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, path="/", httponly=True,
                            samesite="strict", secure=request.url.scheme == "https")
        return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, source=Depends(get_source)):
    token = request.cookies.get(COOKIE)
    user = source.session_user(hash_token(token)) if token else None
    if token:
        source.delete_session(hash_token(token))
    if user:
        source.log(user["username"], "auth.logout", "user", user["id"])
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict")


@router.get("/me", response_model=User)
def me(user=Depends(current_user)):
    return user
