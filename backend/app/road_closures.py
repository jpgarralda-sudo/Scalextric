"""Road closure routes: report a closed stretch of road and verify it (T33). Drawing them is T34."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictFloat

from app.auth import current_user
from app.data_source import Conflict, get_source
from app.incidents import Verification, VerificationChange, _text, _unprocessable, in_area

router = APIRouter(prefix="/api/road-closures", tags=["road-closures"])


class LineString(BaseModel):
    """GeoJSON LineString, positions in [lon, lat] order. StrictFloat refuses "41.0" and true."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["LineString"]
    coordinates: Annotated[list[tuple[StrictFloat, StrictFloat]], Field(min_length=2)]


class RoadClosure(BaseModel):
    id: int
    description: str
    segment: LineString | None
    call_id: int | None
    verification_status: Verification
    verification_source: str | None
    verified_by: str | None
    verified_at: datetime | None
    created_at: datetime


class NewRoadClosure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: _text(500)
    segment: LineString | None = None
    call_id: int | None = None


@router.get("", response_model=list[RoadClosure])
def list_road_closures(source=Depends(get_source)):
    return source.list_road_closures()


@router.post("", response_model=RoadClosure, status_code=201)
def create_road_closure(new: NewRoadClosure, source=Depends(get_source), user=Depends(current_user)):
    if new.segment and not in_area(source.list_municipalities(), new.segment.coordinates):
        raise _unprocessable("outside_area", "El tramo se sale de la comarca del Jiloca.")
    # shortcut: reads every call to check one id; fine for a simulation's few hundred calls
    if new.call_id is not None and new.call_id not in {c["id"] for c in source.list_calls(include_history=True)}:
        raise _unprocessable("unknown_call", f"No existe la llamada {new.call_id}.")
    return source.create_road_closure(new.model_dump(), user["username"])


@router.post("/{closure_id}/verification", response_model=RoadClosure)
def verify_road_closure(closure_id: int, change: VerificationChange, source=Depends(get_source),
                        user=Depends(current_user)):
    try:
        closure = source.verify_road_closure(closure_id, change.status, change.source, user["username"],
                                             change.reason)
    except Conflict as error:
        raise HTTPException(409, detail={"code": error.code, "message": "El corte ya tiene ese estado."}) from error
    if closure is None:
        raise HTTPException(404, detail={"code": "road_closure_not_found", "message": "No existe el corte."})
    return closure
