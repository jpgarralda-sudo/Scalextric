"""Admin area: users and the audit log. Every route needs an admin session (auth.require_admin)."""

import re
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.auth import require_admin
from app.data_source import Conflict, get_source
from app.passwords import hash_password

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

# Same rule as the CHECK on users.email: reserved domains only, so no address can be real
EMAIL = re.compile(r"^[^@\s]+@([a-z0-9-]+\.)*(example\.(com|org|net)|example|test)$", re.IGNORECASE)

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Password = Annotated[str, StringConstraints(min_length=8, max_length=256)]


class AdminUser(BaseModel):
    id: int
    username: str
    first_name: str
    last_name: str
    email: str
    is_admin: bool
    active: bool


Reason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None


class NewUser(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Reason = None  # optional: why, kept in audit_log

    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    first_name: Text
    last_name: Text
    email: Text
    is_admin: bool = False
    active: bool = True
    password: Password


class UserChanges(BaseModel):
    """The username never changes: audit_log uses it as the author."""

    model_config = ConfigDict(extra="forbid")
    reason: Reason = None  # optional: why, kept in audit_log

    first_name: Text | None = None
    last_name: Text | None = None
    email: Text | None = None
    is_admin: bool | None = None
    active: bool | None = None


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Reason = None  # optional: why, kept in audit_log

    password: Password


class AuditEntry(BaseModel):
    id: int
    occurred_at: datetime
    actor: str
    action: str
    entity_type: str
    entity_id: int | None
    reason: str | None
    details: dict[str, Any] | None


def check_email(email: str) -> None:
    if not EMAIL.match(email):
        raise HTTPException(422, detail={"code": "invalid_email", "message":
                                         "El correo debe ser de un dominio reservado, como @example.com."})


def conflict(error: Conflict) -> HTTPException:
    messages = {"username_taken": "Ese nombre de usuario ya existe.", "email_taken": "Ese correo ya está en uso."}
    return HTTPException(409, detail={"code": error.code, "message": messages[error.code]})


def not_found(user_id: int) -> HTTPException:
    return HTTPException(404, detail={"code": "user_not_found", "message": f"No existe el usuario {user_id}."})


@router.get("/users", response_model=list[AdminUser])
def list_users(source=Depends(get_source)):
    return source.list_users()


@router.post("/users", response_model=AdminUser, status_code=201)
def create_user(new: NewUser, source=Depends(get_source), admin=Depends(require_admin)):
    check_email(new.email)
    fields = new.model_dump(exclude={"password", "reason"})
    try:
        return source.create_user(fields, hash_password(new.password), admin["username"], reason=new.reason)
    except Conflict as error:
        raise conflict(error) from error


@router.patch("/users/{user_id}", response_model=AdminUser)
def update_user(user_id: int, changes: UserChanges, source=Depends(get_source), admin=Depends(require_admin)):
    values = changes.model_dump(exclude_none=True, exclude={"reason"})
    if "email" in values:
        check_email(values["email"])
    # The platform must never be left without someone who can manage it
    if user_id == admin["id"] and (values.get("active") is False or values.get("is_admin") is False):
        raise HTTPException(409, detail={"code": "cannot_change_self", "message":
                                         "No puedes desactivarte ni quitarte la administración a ti mismo."})
    try:
        user = source.update_user(user_id, values, admin["username"], reason=changes.reason)
    except Conflict as error:
        raise conflict(error) from error
    if user is None:
        raise not_found(user_id)
    return user


@router.put("/users/{user_id}/password", status_code=204)
def set_password(user_id: int, change: PasswordChange, source=Depends(get_source), admin=Depends(require_admin)):
    # Also closes every session of that user
    if not source.set_password(user_id, hash_password(change.password), admin["username"],
                               reason=change.reason):
        raise not_found(user_id)


@router.get("/audit", response_model=list[AuditEntry])
def list_audit(actor: str | None = None, source=Depends(get_source)):
    return source.list_audit(actor)
