"""Vehicle inventory routes (T14). assignable/blocked_reason come with T19 and T20."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from app.data_source import get_source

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


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Status
    reason: str | None = None  # the author is the session user (auth.current_user)


@router.get("", response_model=list[Vehicle])
def list_vehicles(status: Status | None = None, source=Depends(get_source)):
    return source.list_vehicles(status)


@router.patch("/{vehicle_id}", response_model=Vehicle)
def change_status(vehicle_id: int, change: StatusChange, source=Depends(get_source)):
    # reason is accepted now; writing it to audit_log with the session user is T18.
    vehicle = source.set_vehicle_status(vehicle_id, change.status)
    if vehicle is None:
        raise HTTPException(404, detail={"code": "vehicle_not_found",
                                         "message": f"No existe el vehículo {vehicle_id}."})
    return vehicle
