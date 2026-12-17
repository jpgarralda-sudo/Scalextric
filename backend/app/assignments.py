"""Deployed resources (T35): vehicles sent to an incident. Only a person calls these routes."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from app.auth import current_user
from app.data_source import Conflict, Missing, get_source

router = APIRouter(prefix="/api", tags=["assignments"])


class Assignment(BaseModel):
    id: int
    incident_id: int
    vehicle_id: int | None
    personnel_id: int | None
    assigned_by: str
    assigned_at: datetime
    released_at: datetime | None


class NewAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicle_id: int  # people travel with their vehicle: they are not sent on their own


CONFLICTS = {
    "incident_closed": "El incidente está cerrado.",
    "incident_dismissed": "El incidente está descartado: no se le envían medios.",
    "vehicle_retired": "El vehículo está retirado y no se puede usar.",
    "vehicle_assigned": "El vehículo ya está asignado a un incidente.",
    "vehicle_not_available": "El vehículo no está disponible.",
    "vehicle_blocked": "El vehículo tiene una avería abierta o la ITV caducada: no se puede enviar.",
    "crew_incomplete": "El vehículo no tiene la dotación mínima: no se puede enviar.",
    "already_released": "El medio ya estaba liberado.",
}

MISSING = {
    "incident_not_found": "No existe el incidente.",
    "vehicle_not_found": "No existe el vehículo.",
    "assignment_not_found": "No existe la asignación.",
}


def _run(action):
    """Turn the data source's answers into HTTP: Missing -> 404, Conflict -> 409."""
    try:
        return action()
    except Missing as error:
        raise HTTPException(404, detail={"code": error.code, "message": MISSING[error.code]}) from error
    except Conflict as error:
        raise HTTPException(409, detail={"code": error.code, "message": CONFLICTS[error.code]}) from error


@router.post("/incidents/{incident_id}/assignments", response_model=Assignment, status_code=201)
def assign(incident_id: int, new: NewAssignment, source=Depends(get_source), user=Depends(current_user)):
    return _run(lambda: source.assign_vehicle(incident_id, new.vehicle_id, user["username"]))


@router.get("/assignments", response_model=list[Assignment])
def list_assignments(active: bool = False, source=Depends(get_source)):
    return source.list_assignments(active)


@router.post("/assignments/{assignment_id}/release", response_model=Assignment)
def release(assignment_id: int, source=Depends(get_source), user=Depends(current_user)):
    return _run(lambda: source.release_assignment(assignment_id, user["username"]))
