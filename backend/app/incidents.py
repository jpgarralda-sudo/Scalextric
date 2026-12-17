"""Incident routes: create by hand, verify, close and reopen (part A of incidents on the map)."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints, computed_field, model_validator

from app.auth import current_user
from app.data_source import Conflict, get_source

# Same values as the CHECK constraints in migration 006.
EventType = Literal["generic", "fire", "collapse", "traffic_accident", "flood", "rescue", "road_closure", "other"]
Verification = Literal["unverified", "confirmed", "dismissed"]


def _text(max_length: int):
    """Trimmed text: blank or only spaces is rejected (422)."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


# Margin around the municipalities' points, in degrees (about 10 km)
AREA_MARGIN = 0.1


def in_area(towns: list[dict], points: list[tuple[float, float]]) -> bool:
    """Every (lon, lat) inside the box around the municipalities plus the margin.

    The box is convex, so a line whose vertices are inside stays inside.
    """
    lats, lons = [town["lat"] for town in towns], [town["lon"] for town in towns]
    return all(min(lats) - AREA_MARGIN <= lat <= max(lats) + AREA_MARGIN
               and min(lons) - AREA_MARGIN <= lon <= max(lons) + AREA_MARGIN for lon, lat in points)

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


class Incident(BaseModel):
    id: int
    event_type: EventType
    custom_type: str | None
    municipality: str | None
    description: str | None
    lat: float | None  # null: not located yet (only AI incidents, part C)
    lon: float | None
    radius_m: float | None = None  # 0: an exact point; above 0: an estimated zone (AI incidents); null: not located
    origin: Literal["manual", "ai"]
    created_by: str | None
    created_at: datetime
    verification_status: Verification
    verification_source: str | None
    verified_by: str | None
    verified_at: datetime | None
    closed_at: datetime | None
    closed_by: str | None
    closure_reason: str | None

    @computed_field
    @property
    def code(self) -> str:
        """The id people see and say on the radio."""
        return f"INC-{self.id:04d}"


class NewIncident(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_type: EventType
    custom_type: _text(60) | None = None
    municipality: _text(100)
    description: _text(500) | None = None
    lat: float
    lon: float

    @model_validator(mode="after")
    def custom_type_only_for_other(self):
        if (self.event_type == "other") != (self.custom_type is not None):
            raise ValueError("custom_type is required for 'other' and only for 'other'")
        return self


class VerificationChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Verification
    source: _text(500) | None = None
    reason: _text(500) | None = None

    @model_validator(mode="after")
    def source_or_reason(self):
        # Confirming needs who saw it (CLAUDE.md); any other change needs why
        if self.status == "confirmed" and self.source is None:
            raise ValueError("source is required to confirm")
        if self.status != "confirmed" and self.reason is None:
            raise ValueError("reason is required")
        return self


class ReasonBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: _text(500)


CONFLICTS = {
    "incident_closed": "El incidente está cerrado.",
    "incident_open": "El incidente no está cerrado.",
    "same_status": "El incidente ya tiene ese estado.",
}


def _unprocessable(code: str, message: str) -> HTTPException:
    return HTTPException(422, detail={"code": code, "message": message})


def _run(action):
    """Turn the data source's answers into HTTP: Conflict -> 409, None -> 404."""
    try:
        incident = action()
    except Conflict as error:
        raise HTTPException(409, detail={"code": error.code, "message": CONFLICTS[error.code]}) from error
    if incident is None:
        raise HTTPException(404, detail={"code": "incident_not_found", "message": "No existe el incidente."})
    return incident


@router.get("", response_model=list[Incident])
def list_incidents(include_closed: bool = False, source=Depends(get_source)):
    return source.list_incidents(include_closed)


@router.post("", response_model=Incident, status_code=201)
def create_incident(new: NewIncident, source=Depends(get_source), user=Depends(current_user)):
    towns = source.list_municipalities()
    if new.municipality not in {town["name"] for town in towns}:
        raise _unprocessable("unknown_municipality", f"No existe el municipio {new.municipality}.")
    if not in_area(towns, [(new.lon, new.lat)]):
        raise _unprocessable("outside_area", "El punto está fuera de la comarca del Jiloca.")
    return source.create_incident(new.model_dump(), user["username"])


@router.post("/{incident_id}/verification", response_model=Incident)
def verify_incident(incident_id: int, change: VerificationChange, source=Depends(get_source),
                    user=Depends(current_user)):
    return _run(lambda: source.verify_incident(incident_id, change.status, change.source, user["username"],
                                               change.reason))


@router.post("/{incident_id}/close", response_model=Incident)
def close_incident(incident_id: int, body: ReasonBody, source=Depends(get_source), user=Depends(current_user)):
    return _run(lambda: source.close_incident(incident_id, user["username"], body.reason))


@router.post("/{incident_id}/reopen", response_model=Incident)
def reopen_incident(incident_id: int, body: ReasonBody, source=Depends(get_source), user=Depends(current_user)):
    return _run(lambda: source.reopen_incident(incident_id, user["username"], body.reason))
