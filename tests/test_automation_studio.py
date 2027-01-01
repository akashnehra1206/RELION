import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from relion_api.contracts.automation_studio import (
    AutomationFramework,
    ScriptGenerationRequest,
)
from relion_api.routes.automation_studio import router
from relion_api.services import automation_studio


def _request() -> ScriptGenerationRequest:
    return ScriptGenerationRequest(
        framework=AutomationFramework.PLAYWRIGHT_TYPESCRIPT,
        scenario="A registered user can sign in and see the account dashboard.",
        repository_context="Use the existing authenticatedPage fixture.",
        constraints=["Do not use fixed sleeps", "Keep assertions user-visible"],
    )


def test_prompt_includes_framework_and_supplied_repository_context():
    messages = automation_studio.build_generation_prompt(_request())
    prompt = messages[1]["content"]
    assert "Playwright Test" in prompt
    assert "authenticatedPage" in prompt
    assert "Do not use fixed sleeps" in prompt
    assert "If a selector or URL is unknown" in prompt


def test_request_rejects_blank_scenario():
    with pytest.raises(ValueError, match="scenario must contain"):
        ScriptGenerationRequest(
            framework=AutomationFramework.SELENIUM_JAVA,
            scenario=" " * 25,
        )


def test_generate_script_uses_provider_and_validates_response(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "generated_code": "test('sign in', async () => {});",
                            "assumptions": ["The authenticatedPage fixture exists."],
                            "dependencies": ["@playwright/test"],
                            "review_notes": ["Replace TODO selectors."],
                        })
                    }
                }]
            }

    captured = {}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured["payload"] = kwargs["json"]
        return FakeResponse()

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("RELION_OPENAI_MODEL", "test-model")
    monkeypatch.setattr(automation_studio.requests, "post", fake_post)

    result = automation_studio.generate_script(_request())

    assert result.model == "test-model"
    assert result.framework == AutomationFramework.PLAYWRIGHT_TYPESCRIPT
    assert result.generated_code == "test('sign in', async () => {});"
    assert result.assumptions == ["The authenticatedPage fixture exists."]
    assert captured["url"] == "https://api.openai.com/v1/chat/completions"
    assert captured["payload"]["response_format"] == {"type": "json_object"}


def test_generate_script_requires_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(automation_studio.AutomationStudioConfigurationError):
        automation_studio.generate_script(_request())


def test_generate_script_rejects_invalid_provider_payload(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "{not-json"}}]}

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(
        automation_studio.requests, "post", lambda *args, **kwargs: FakeResponse()
    )
    with pytest.raises(automation_studio.AutomationStudioProviderError):
        automation_studio.generate_script(_request())


def test_generation_endpoint_returns_reviewable_draft(monkeypatch):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    monkeypatch.setenv("RELION_GITHUB_INGESTION_KEY", "test-ingestion-key")
    monkeypatch.setattr(
        "relion_api.routes.automation_studio.generate_script",
        lambda request: automation_studio.ScriptGenerationResponse(
            framework=request.framework,
            model="test-model",
            generated_code="// generated draft",
            assumptions=["Review fixture names."],
        ),
    )
    response = TestClient(app).post(
        "/api/v1/automation-studio/generate",
        headers={"X-RELION-GITHUB-INGESTION-KEY": "test-ingestion-key"},
        json={
            "framework": "cypress_javascript",
            "scenario": "A customer can search for an available product.",
        },
    )
    assert response.status_code == 200
    assert response.json()["generated_code"] == "// generated draft"
    assert response.json()["framework"] == "cypress_javascript"



def test_generation_endpoint_rejects_missing_ingestion_key(monkeypatch):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    monkeypatch.setenv("RELION_GITHUB_INGESTION_KEY", "expected-key")
    response = TestClient(app).post(
        "/api/v1/automation-studio/generate",
        json={
            "framework": "playwright_typescript",
            "scenario": "A user can complete the checkout journey.",
        },
    )
    assert response.status_code == 401
