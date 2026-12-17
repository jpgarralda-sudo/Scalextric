"""Incoming calls (T26): receive and list. Grouping and AI extraction are other tasks."""

from datetime import datetime, time as TimeOfDay
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app import call_seed
from app.auth import current_user, require_admin
from app.data_source import Conflict, get_source

MADRID = ZoneInfo("Europe/Madrid")

router = APIRouter(prefix="/api/calls", tags=["calls"])


class Call(BaseModel):
    id: int
    code: str
    received_at: datetime
    text: str
    caller_lat: float | None
    caller_lon: float | None
    observed_bearing: float | None
    extraction: dict[str, Any] | None
    incident_id: int | None
    grouping_reason: str | None


class NewCall(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
    time: TimeOfDay | None = None  # HH:MM:SS of today in Madrid; empty means now
    caller_lat: Annotated[float, Field(ge=-90, le=90)] | None = None
    caller_lon: Annotated[float, Field(ge=-180, le=180)] | None = None
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


def _in_madrid(call: dict) -> dict:
    """The database answers in UTC; the contract shows Madrid time."""
    return {**call, "received_at": call["received_at"].astimezone(MADRID)}


@router.get("", response_model=list[Call])
def list_calls(include_history: bool = False, source=Depends(get_source)):
    """The last 24 hours (what the map shows), or every call with include_history."""
    return [_in_madrid(c) for c in source.list_calls(include_history)]


@router.post("", response_model=Call, status_code=201)
def receive_call(new: NewCall, source=Depends(get_source), user=Depends(current_user)):
    if (new.caller_lat is None) != (new.caller_lon is None):
        raise HTTPException(422, detail={"code": "invalid_request",
                                         "message": "Datos no válidos: caller_lat, caller_lon."})
    now = datetime.now(MADRID)
    fields = {"code": new.code, "text": new.text, "caller_lat": new.caller_lat, "caller_lon": new.caller_lon,
              "received_at": datetime.combine(now.date(), new.time, MADRID) if new.time else now}
    try:
        return _in_madrid(source.create_call(fields, user["username"]))
    except Conflict as error:
        raise HTTPException(409, detail={"code": error.code,
                                         "message": f"Ya existe una llamada con el código {new.code}."}) from error


# Loading the scripted test calls is an admin action
admin_router = APIRouter(prefix="/api/admin/calls", tags=["admin"], dependencies=[Depends(require_admin)])


class SeedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


@admin_router.post("/seed", status_code=201)
def seed_calls(body: SeedRequest, source=Depends(get_source), user=Depends(require_admin)) -> dict[str, int]:
    calls = call_seed.build_seed(call_seed.load_script(), call_seed.now())
    try:
        return {"count": source.seed_calls(calls, user["username"], body.reason)}
    except Conflict as error:
        raise HTTPException(409, detail={"code": error.code,
                                         "message": "Las llamadas de prueba ya se han cargado en este minuto."}) from error
