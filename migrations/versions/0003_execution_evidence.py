"""Add execution evidence artifacts."""
from alembic import op
import sqlalchemy as sa

revision = "0003_execution_evidence"
down_revision = "0002_repo_integrations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evidence_artifacts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("execution_id", sa.Integer(), sa.ForeignKey("executions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("test_result_id", sa.Integer(), sa.ForeignKey("test_results.id", ondelete="SET NULL"), nullable=True),
        sa.Column("original_filename", sa.String(500), nullable=False),
        sa.Column("media_type", sa.String(120), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False, unique=True),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("execution_id", "content_sha256", name="uq_evidence_execution_sha256"),
    )
    op.create_index("ix_evidence_artifacts_execution_id", "evidence_artifacts", ["execution_id"])
    op.create_index("ix_evidence_artifacts_test_result_id", "evidence_artifacts", ["test_result_id"])
    op.create_index("ix_evidence_execution_test", "evidence_artifacts", ["execution_id", "test_result_id"])
    op.create_index("ix_evidence_artifacts_content_sha256", "evidence_artifacts", ["content_sha256"])


def downgrade() -> None:
    op.drop_index("ix_evidence_artifacts_content_sha256", table_name="evidence_artifacts")
    op.drop_index("ix_evidence_execution_test", table_name="evidence_artifacts")
    op.drop_index("ix_evidence_artifacts_test_result_id", table_name="evidence_artifacts")
    op.drop_index("ix_evidence_artifacts_execution_id", table_name="evidence_artifacts")
    op.drop_table("evidence_artifacts")
