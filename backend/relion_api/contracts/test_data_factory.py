from enum import StrEnum

from pydantic import BaseModel, Field, field_validator, model_validator

from relion_api.contracts.automation_studio import AutomationFramework


class TestDataFieldType(StrEnum):
    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    DATE = "date"
    DATETIME = "datetime"
    EMAIL = "email"
    UUID = "uuid"
    ENUM = "enum"


class TestDataSetStatus(StrEnum):
    DRAFT = "draft"
    READY = "ready"
    ARCHIVED = "archived"


class TestDataFieldDefinition(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    type: TestDataFieldType
    required: bool = True
    description: str | None = Field(default=None, max_length=500)
    options: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("options")
    @classmethod
    def clean_options(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values if value.strip()]
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("enum options must be unique")
        return cleaned

    @model_validator(mode="after")
    def validate_options(self):
        if self.type == TestDataFieldType.ENUM and not self.options:
            raise ValueError("enum fields require at least one option")
        if self.type != TestDataFieldType.ENUM and self.options:
            raise ValueError("options are only supported for enum fields")
        return self


class TestDataSetCreateRequest(BaseModel):
    project_slug: str = Field(min_length=1, max_length=120, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    framework: AutomationFramework
    fields: list[TestDataFieldDefinition] = Field(min_length=1, max_length=100)
    target_record_count: int = Field(default=10, ge=1, le=10000)
    seed: int | None = None
    tags: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("name", "project_slug")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("value must contain non-whitespace text")
        return cleaned

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values if value.strip()]
        if any(len(value) > 80 for value in cleaned):
            raise ValueError("tags must be 80 characters or fewer")
        return list(dict.fromkeys(cleaned))

    @model_validator(mode="after")
    def field_names_must_be_unique(self):
        names = [item.name for item in self.fields]
        if len(names) != len(set(names)):
            raise ValueError("field names must be unique")
        return self


class TestDataSetResponse(BaseModel):
    id: int
    project_slug: str
    name: str
    description: str | None
    framework: AutomationFramework
    status: TestDataSetStatus
    fields: list[TestDataFieldDefinition]
    target_record_count: int
    record_count: int
    seed: int | None
    tags: list[str]
    created_at: str
    updated_at: str


class TestDataRecordResponse(BaseModel):
    id: int
    dataset_id: int
    record_index: int
    data: dict[str, object]
    created_at: str
