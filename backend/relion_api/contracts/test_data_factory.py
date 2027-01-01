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
    minimum: int | float | None = None
    maximum: int | float | None = None
    min_length: int | None = Field(default=None, ge=1, le=255)
    max_length: int | None = Field(default=None, ge=1, le=255)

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
    def validate_constraints(self):
        if self.type == TestDataFieldType.ENUM and not self.options:
            raise ValueError("enum fields require at least one option")
        if self.type != TestDataFieldType.ENUM and self.options:
            raise ValueError("options are only supported for enum fields")
        if self.type not in (TestDataFieldType.INTEGER, TestDataFieldType.NUMBER):
            if self.minimum is not None or self.maximum is not None:
                raise ValueError("minimum and maximum are only supported for numeric fields")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("minimum cannot be greater than maximum")
        if self.type == TestDataFieldType.INTEGER:
            for bound in (self.minimum, self.maximum):
                if bound is not None and not float(bound).is_integer():
                    raise ValueError("integer fields require whole-number minimum and maximum values")
        if self.type not in (TestDataFieldType.STRING, TestDataFieldType.EMAIL):
            if self.min_length is not None or self.max_length is not None:
                raise ValueError("min_length and max_length are only supported for string and email fields")
        if self.min_length is not None and self.max_length is not None and self.min_length > self.max_length:
            raise ValueError("min_length cannot be greater than max_length")
        if self.type == TestDataFieldType.EMAIL and self.max_length is not None and self.max_length < 18:
            raise ValueError("email max_length must be at least 18")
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
    metadata: dict[str, object]
    created_at: str
    updated_at: str


class TestDataRecordResponse(BaseModel):
    id: int
    dataset_id: int
    record_index: int
    data: dict[str, object]
    created_at: str
