from fastapi import APIRouter, HTTPException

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


@router.post("/generate", response_model=ScriptGenerationResponse)
def generate_automation_script(
    request: ScriptGenerationRequest,
) -> ScriptGenerationResponse:
    """Generate a framework-aware draft for human review; never execute or commit it."""
    try:
        return generate_script(request)
    except AutomationStudioConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AutomationStudioProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
