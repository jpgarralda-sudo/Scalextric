from fastapi import FastAPI

app = FastAPI(title="Scalextric API (SIMULATION)")


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check: confirms the API process is up."""
    return {"status": "ok"}
