import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import (admin, admin_resources, assignments, auth, auto_grouping, calls, equipment, incidents,
                 reference, road_closures, vehicles)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Phase A: with AUTO_GROUP=on, incoming calls are grouped automatically every 20 seconds."""
    stop = auto_grouping.start() if auto_grouping.enabled() else None
    yield
    if stop:
        stop.set()


app = FastAPI(title="Scalextric API (SIMULATION)", lifespan=lifespan)

# CORS_ORIGINS accepts a comma-separated list of allowed origins.
# In development the Vite dev server is the only origin; in production set
# the public domain via the CORS_ORIGINS environment variable or ConfigMap.
_cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(CORSMiddleware, allow_origins=_cors_origins,
                   allow_methods=["*"], allow_headers=["*"])

# Every data route needs a valid session; /health and login/logout stay open
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(admin_resources.router)
app.include_router(reference.router, dependencies=[Depends(auth.current_user)])
app.include_router(vehicles.router, dependencies=[Depends(auth.current_user)])
app.include_router(incidents.router, dependencies=[Depends(auth.current_user)])
app.include_router(road_closures.router, dependencies=[Depends(auth.current_user)])
app.include_router(calls.router, dependencies=[Depends(auth.current_user)])
app.include_router(calls.admin_router)
app.include_router(assignments.router, dependencies=[Depends(auth.current_user)])
app.include_router(equipment.router, dependencies=[Depends(auth.current_user)])


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc: RequestValidationError):
    """Malformed input: same error shape as the rest of the API (see docs/api-contract.md)."""
    fields = sorted({str(err["loc"][-1]) for err in exc.errors() if err.get("loc")})
    return JSONResponse(status_code=422, content={"detail": {
        "code": "invalid_request",
        "message": "Datos no válidos: " + (", ".join(fields) or "petición") + ".",
    }})


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check: confirms the API process is up."""
    return {"status": "ok"}
