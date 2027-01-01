from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class AutomationFramework(StrEnum):
    PLAYWRIGHT_TYPESCRIPT = "playwright_typescript"
    SELENIUM_JAVA = "selenium_java"
    CYPRESS_JAVASCRIPT = "cypress_javascript"


class ScriptGenerationRequest(BaseModel):
    framework: AutomationFramework
    scenario: str = Field(min_length=20, max_length=12000)
    repository_context: str | None = Field(default=None, max_length=12000)
    constraints: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("scenario")
    @classmethod
    def scenario_must_contain_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("scenario must contain non-whitespace text")
        return value.strip()

    @field_validator("repository_context")
    @classmethod
    def context_must_contain_text(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            return value or None
        return None

    @field_validator("constraints")
    @classmethod
    def clean_constraints(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values if value.strip()]
        if any(len(value) > 500 for value in cleaned):
            raise ValueError("each constraint must be 500 characters or fewer")
        return cleaned


class ScriptGenerationResponse(BaseModel):
    framework: AutomationFramework
    model: str
    generated_code: str
    assumptions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    review_notes: list[str] = Field(default_factory=list)
