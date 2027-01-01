from datetime import UTC, datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from relion_api.db.base import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    executions: Mapped[list["Execution"]] = relationship(back_populates="project")
    test_data_sets: Mapped[list["TestDataSet"]] = relationship(back_populates="project")


class Execution(Base):
    __tablename__ = "executions"
    __table_args__ = (Index("ix_execution_project_started", "project_id", "started_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    external_execution_id: Mapped[str] = mapped_column(String(255), index=True)
    framework: Mapped[str] = mapped_column(String(80), index=True)
    schema_version: Mapped[str] = mapped_column(String(20), default="1.0")
    status: Mapped[str] = mapped_column(String(20), index=True)
    total: Mapped[int] = mapped_column(Integer, default=0)
    passed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    unknown: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    branch: Mapped[str | None] = mapped_column(String(255), nullable=True)
    commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    run_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    project: Mapped[Project] = relationship(back_populates="executions")
    tests: Mapped[list["TestResultRecord"]] = relationship(back_populates="execution", cascade="all, delete-orphan")
    observations: Mapped[list["IngestionObservation"]] = relationship(back_populates="execution", cascade="all, delete-orphan")


class TestResultRecord(Base):
    __tablename__ = "test_results"
    __table_args__ = (Index("ix_test_execution_status", "execution_id", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    execution_id: Mapped[int] = mapped_column(ForeignKey("executions.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(500))
    suite: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    stack_trace: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_test_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    execution: Mapped[Execution] = relationship(back_populates="tests")


class IngestionObservation(Base):
    __tablename__ = "ingestion_observations"
    __table_args__ = (UniqueConstraint("source_type", "source_reference", "content_sha256", name="uq_ingestion_observation_source_hash"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    execution_id: Mapped[int] = mapped_column(ForeignKey("executions.id", ondelete="CASCADE"), index=True)
    source_type: Mapped[str] = mapped_column(String(40), index=True)
    source_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    original_filename: Mapped[str | None] = mapped_column(String(500), nullable=True)
    content_sha256: Mapped[str] = mapped_column(String(64), index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    execution: Mapped[Execution] = relationship(back_populates="observations")


class RepositoryIntegration(Base):
    __tablename__ = "repository_integrations"
    __table_args__ = (UniqueConstraint("repository", "source_type", name="uq_repo_integration_source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    repository: Mapped[str] = mapped_column(String(200))
    project_slug: Mapped[str] = mapped_column(String(120))
    framework: Mapped[str] = mapped_column(String(80))
    source_type: Mapped[str] = mapped_column(String(20))
    report_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    artifact_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    evidence_patterns: Mapped[list[str]] = mapped_column(JSON, default=list)
    branch: Mapped[str] = mapped_column(String(255), default="main")
    enabled: Mapped[bool] = mapped_column(default=True)
    last_run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_commit_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EvidenceArtifact(Base):
    __tablename__ = "evidence_artifacts"
    __table_args__ = (
        UniqueConstraint("execution_id", "content_sha256", name="uq_evidence_execution_sha256"),
        Index("ix_evidence_execution_test", "execution_id", "test_result_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    execution_id: Mapped[int] = mapped_column(ForeignKey("executions.id", ondelete="CASCADE"), index=True)
    test_result_id: Mapped[int | None] = mapped_column(
        ForeignKey("test_results.id", ondelete="SET NULL"), nullable=True, index=True
    )
    original_filename: Mapped[str] = mapped_column(String(500))
    source_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    media_type: Mapped[str] = mapped_column(String(120))
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    size_bytes: Mapped[int] = mapped_column(Integer)
    content_sha256: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TestDataSet(Base):
    """A named, versionable test-data definition owned by a RELION project."""

    __tablename__ = "test_data_sets"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_test_data_set_project_name"),
        CheckConstraint("target_record_count >= 1", name="ck_test_data_set_target_count_positive"),
        Index("ix_test_data_set_project_status", "project_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    framework: Mapped[str] = mapped_column(String(80), index=True)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    schema_json: Mapped[list[dict]] = mapped_column(JSON)
    target_record_count: Mapped[int] = mapped_column(Integer, default=10)
    record_count: Mapped[int] = mapped_column(Integer, default=0)
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    project: Mapped[Project] = relationship(back_populates="test_data_sets")
    records: Mapped[list["TestDataRecord"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan", order_by="TestDataRecord.record_index"
    )


class TestDataRecord(Base):
    """One generated data row; records are separate to avoid unbounded dataset JSON blobs."""

    __tablename__ = "test_data_records"
    __table_args__ = (
        UniqueConstraint("dataset_id", "record_index", name="uq_test_data_record_dataset_index"),
        CheckConstraint("record_index >= 0", name="ck_test_data_record_index_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("test_data_sets.id", ondelete="CASCADE"), index=True)
    record_index: Mapped[int] = mapped_column(Integer)
    data_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    dataset: Mapped[TestDataSet] = relationship(back_populates="records")
