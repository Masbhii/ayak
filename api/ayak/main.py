from fastapi import FastAPI

app = FastAPI(title="Ayak API", version="1.0.0")


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    """Liveness check endpoint."""
    return {"status": "ok", "version": "1.0.0"}
