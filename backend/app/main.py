from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import reference, vehicles

app = FastAPI(title="Scalextric API (SIMULATION)")

# The web runs on the Vite dev server during development.
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"],
                   allow_methods=["*"], allow_headers=["*"])

app.include_router(reference.router)
app.include_router(vehicles.router)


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
