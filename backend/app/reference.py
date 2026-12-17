"""Reference geography routes: municipalities, localities and bases (docs/api-contract.md, section 2)."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.data_source import get_source

router = APIRouter(prefix="/api", tags=["reference"])


class Municipality(BaseModel):
    ine_code: str
    name: str
    lat: float
    lon: float


class Locality(BaseModel):
    ine_code: str
    name: str
    municipality: str  # name of the municipality it belongs to
    lat: float
    lon: float


class Base(BaseModel):
    id: int
    name: str
    municipality_code: str | None  # null for bases outside the Jiloca
    lat: float
    lon: float


@router.get("/municipalities", response_model=list[Municipality])
def list_municipalities(source=Depends(get_source)):
    return source.list_municipalities()


@router.get("/localities", response_model=list[Locality])
def list_localities(source=Depends(get_source)):
    return source.list_localities()


@router.get("/bases", response_model=list[Base])
def list_bases(source=Depends(get_source)):
    return source.list_bases()
