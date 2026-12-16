"""Vehicle inventory routes (T14). blocked_by (T20): what keeps a vehicle from being dispatched."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.auth import current_user
from app.data_source import Conflict, get_source

# Same values as the CHECK constraint on vehicles.status.
Status = Literal["available", "en_route", "on_scene", "returning", "out_of_service"]

router = APIRouter(prefix="/api/vehicles", tags=["vehicles"])


class Vehicle(BaseModel):
    id: int
    call_sign: str
    type: str
    status: Status
    base_id: int | None
    min_crew: int
    crew_count: int
    water_capacity_l: int
    fuel_percent: int
    blocked_by: list[Literal["breakdown", "itv_expired"]]  # empty: it can be dispatched


CONFLICTS = {
    "vehicle_retired": "El vehículo está retirado y no se puede usar.",
    "vehicle_blocked": "El vehículo tiene una avería abierta o la ITV caducada: no se puede enviar.",
    "crew_incomplete": "El vehículo no tiene la dotación mínima: no se puede enviar.",
}


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Status
    # The author is the session user (auth.current_user). Bounded: both end up in audit_log
    reason: Annotated[str, StringConstraints(max_length=500)] | None = None
    municipality_code: Annotated[str, StringConstraints(max_length=5)] | None = None  # where a dispatch goes


@router.get("", response_model=list[Vehicle])
def list_vehicles(status: Status | None = None, source=Depends(get_source)):
    return source.list_vehicles(status)


@router.patch("/{vehicle_id}", response_model=Vehicle)
def change_status(vehicle_id: int, change: StatusChange, source=Depends(get_source),
                  user=Depends(current_user)):
    if change.municipality_code and change.municipality_code not in {
            m["ine_code"] for m in source.list_municipalities()}:
        raise HTTPException(422, detail={"code": "unknown_municipality",
                                         "message": f"No existe el municipio {change.municipality_code}."})
    try:
        vehicle = source.set_vehicle_status(vehicle_id, change.status, user["username"], change.reason,
                                            change.municipality_code)
    except Conflict as error:
        raise HTTPException(409, detail={"code": error.code, "message": CONFLICTS[error.code]}) from error
    if vehicle is None:
        raise HTTPException(404, detail={"code": "vehicle_not_found",
                                         "message": f"No existe el vehículo {vehicle_id}."})
    return vehicle
