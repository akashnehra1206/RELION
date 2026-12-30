"""Initial RELION execution and ingestion schema."""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("projects", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("slug", sa.String(120), nullable=False), sa.Column("display_name", sa.String(200), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("slug"))
    op.create_index("ix_projects_slug", "projects", ["slug"], unique=True)
    op.create_table("executions", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False), sa.Column("fingerprint", sa.String(64), nullable=False), sa.Column("external_execution_id", sa.String(255), nullable=False), sa.Column("framework", sa.String(80), nullable=False), sa.Column("schema_version", sa.String(20), nullable=False), sa.Column("status", sa.String(20), nullable=False), sa.Column("total", sa.Integer(), nullable=False), sa.Column("passed", sa.Integer(), nullable=False), sa.Column("failed", sa.Integer(), nullable=False), sa.Column("skipped", sa.Integer(), nullable=False), sa.Column("unknown", sa.Integer(), nullable=False), sa.Column("started_at", sa.DateTime(timezone=True)), sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False), sa.Column("duration_ms", sa.Integer()), sa.Column("branch", sa.String(255)), sa.Column("commit_sha", sa.String(64)), sa.Column("run_url", sa.Text()), sa.Column("metadata_json", sa.JSON(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("fingerprint"))
    op.create_index("ix_executions_project_id", "executions", ["project_id"])
    op.create_index("ix_executions_external_execution_id", "executions", ["external_execution_id"])
    op.create_index("ix_executions_framework", "executions", ["framework"])
    op.create_index("ix_executions_status", "executions", ["status"])
    op.create_index("ix_execution_project_started", "executions", ["project_id", "started_at"])
    op.create_table("test_results", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("execution_id", sa.Integer(), sa.ForeignKey("executions.id", ondelete="CASCADE"), nullable=False), sa.Column("name", sa.String(500), nullable=False), sa.Column("suite", sa.String(500)), sa.Column("status", sa.String(20), nullable=False), sa.Column("duration_ms", sa.Integer()), sa.Column("error_message", sa.Text()), sa.Column("stack_trace", sa.Text()), sa.Column("external_test_id", sa.String(255)))
    op.create_index("ix_test_results_execution_id", "test_results", ["execution_id"])
    op.create_index("ix_test_results_status", "test_results", ["status"])
    op.create_index("ix_test_execution_status", "test_results", ["execution_id", "status"])
    op.create_table("ingestion_observations", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("execution_id", sa.Integer(), sa.ForeignKey("executions.id", ondelete="CASCADE"), nullable=False), sa.Column("source_type", sa.String(40), nullable=False), sa.Column("source_reference", sa.String(1000)), sa.Column("original_filename", sa.String(500)), sa.Column("content_sha256", sa.String(64), nullable=False), sa.Column("received_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("source_type", "source_reference", "content_sha256", name="uq_ingestion_observation_source_hash"))
    op.create_index("ix_ingestion_observations_execution_id", "ingestion_observations", ["execution_id"])
    op.create_index("ix_ingestion_observations_source_type", "ingestion_observations", ["source_type"])
    op.create_index("ix_ingestion_observations_content_sha256", "ingestion_observations", ["content_sha256"])

def downgrade() -> None:
    op.drop_table("ingestion_observations")
    op.drop_table("test_results")
    op.drop_table("executions")
    op.drop_table("projects")
