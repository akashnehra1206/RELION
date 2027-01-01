from contextlib import asynccontextmanager

from fastapi import FastAPI

from relion_api.routes import (
    automation_studio,
    executions,
    evidence,
    github,
    health,
    ingestion,
    test_data_factory,
)
from relion_api.services.scheduler import start_discovery_scheduler, stop_discovery_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_discovery_scheduler()
    yield
    stop_discovery_scheduler()


app = FastAPI(title="RELION API", version="0.4.0",
              description="RELION ingestion gateway and QA intelligence API.",
              lifespan=lifespan)
app.include_router(health.router)
app.include_router(automation_studio.router, prefix="/api/v1")
app.include_router(ingestion.router, prefix="/api/v1")
app.include_router(evidence.router, prefix="/api/v1")
app.include_router(executions.router, prefix="/api/v1")
app.include_router(github.router, prefix="/api/v1")
app.include_router(test_data_factory.router, prefix="/api/v1")


@app.get("/")
def root() -> dict[str, str]:
    return {"name": "RELION", "status": "foundation"}
