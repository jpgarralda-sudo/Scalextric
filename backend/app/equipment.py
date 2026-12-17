"""Material stock routes (T16): list it and move units out of and back into the store.

Movements change only the available units. Purchases and retirements change the total
and stay in the admin routes. The warning T16 asks for is `below_minimum`.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.auth import current_user
from app.data_source import Conflict, get_source

router = APIRouter(prefix="/api/equipment", tags=["equipment"])


class Equipment(BaseModel):
    id: int
    type: str
    total_quantity: int
    available_quantity: int
    min_recommended: int
    below_minimum: bool
    location: str
    check_due_date: date | None


CONFLICTS = {
    "equipment_retired": "El material está retirado y no se puede usar.",
    "insufficient_stock": "No hay tantas unidades disponibles.",
    "exceeds_total": "La entrada supera el total registrado. Las compras se dan de alta en administración.",
}


def not_zero(quantity: int) -> int:
    if quantity == 0:
        raise ValueError("a movement cannot be zero")
    return quantity


class Movement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Negative takes units out, positive brings them back
    quantity: Annotated[int, Field(strict=True, ge=-100_000, le=100_000), AfterValidator(not_zero)]
    # The author is the session user (auth.current_user). Bounded: it ends up in audit_log
    reason: Annotated[str, StringConstraints(max_length=500)] | None = None


@router.get("", response_model=list[Equipment])
def list_equipment(source=Depends(get_source)):
    return [item for item in source.list_equipment() if item["retired_at"] is None]


@router.post("/{item_id}/movements", response_model=Equipment)
def move(item_id: int, movement: Movement, source=Depends(get_source), user=Depends(current_user)):
    try:
        item = source.move_equipment(item_id, movement.quantity, user["username"], movement.reason)
    except Conflict as error:
        raise HTTPException(409, detail={"code": error.code, "message": CONFLICTS[error.code]}) from error
    if item is None:
        raise HTTPException(404, detail={"code": "equipment_not_found",
                                         "message": f"No existe el material {item_id}."})
    return item
