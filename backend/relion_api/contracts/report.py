from datetime import datetime, timezone
from enum import StrEnum
from pydantic import BaseModel, Field

class SourceType(StrEnum):
    GITHUB_ACTIONS = "github_actions"
    GITHUB_REPOSITORY = "github_repository"
    MANUAL_UPLOAD = "manual_upload"
    LOCAL_AGENT = "local_agent"

class TestStatus(StrEnum):
    __test__ = False
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    UNKNOWN = "unknown"

class TestResult(BaseModel):
    name: str
    suite: str | None = None
    status: TestStatus = TestStatus.UNKNOWN
    duration_ms: int | None = Field(default=None, ge=0)
    error_message: str | None = None
    stack_trace: str | None = None
    external_test_id: str | None = None

class ExecutionSummary(BaseModel):
    total: int = Field(ge=0)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    skipped: int = Field(ge=0)
    unknown: int = Field(default=0, ge=0)

class ReportEnvelope(BaseModel):
    schema_version: str = "1.0"
    project: str = "unassigned"
    framework: str = "unknown"
    execution_id: str
    source_type: SourceType
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: datetime | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    branch: str | None = None
    commit: str | None = None
    run_url: str | None = None
    source_reference: str | None = None
    original_filename: str | None = None
    summary: ExecutionSummary
    tests: list[TestResult] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)
