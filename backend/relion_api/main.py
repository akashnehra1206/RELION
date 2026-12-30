from fastapi import FastAPI
from relion_api.routes import executions, github, health, ingestion

app = FastAPI(title="RELION API", version="0.3.0", description="RELION ingestion gateway and QA intelligence API.")
app.include_router(health.router)
app.include_router(ingestion.router, prefix="/api/v1")
app.include_router(executions.router, prefix="/api/v1")
app.include_router(github.router, prefix="/api/v1")


@app.get("/")
def root() -> dict[str, str]:
    return {"name": "RELION", "status": "foundation"}
