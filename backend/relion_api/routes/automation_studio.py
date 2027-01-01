import hmac
import os

from fastapi import APIRouter, Header, HTTPException

from relion_api.contracts.automation_studio import (
    ScriptGenerationRequest,
    ScriptGenerationResponse,
)
from relion_api.services.automation_studio import (
    AutomationStudioConfigurationError,
    AutomationStudioProviderError,
    generate_script,
)

router = APIRouter(prefix="/automation-studio", tags=["automation-studio"])


def _authorize_generation(supplied_key: str | None) -> None:
    expected_key = os.getenv("RELION_GITHUB_INGESTION_KEY")
    if not expected_key:
        raise HTTPException(
            503,
            "Automation Studio is disabled until RELION_GITHUB_INGESTION_KEY is configured.",
        )
    if not supplied_key or not hmac.compare_digest(supplied_key, expected_key):
        raise HTTPException(401, "Invalid RELION ingestion key.")


@router.post("/generate", response_model=ScriptGenerationResponse)
def generate_automation_script(
    request: ScriptGenerationRequest,
    ingestion_key: str | None = Header(
        default=None, alias="X-RELION-GITHUB-INGESTION-KEY"
    ),
) -> ScriptGenerationResponse:
    """Generate a framework-aware draft for authenticated human review."""
    _authorize_generation(ingestion_key)
    try:
        return generate_script(request)
    except AutomationStudioConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AutomationStudioProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
