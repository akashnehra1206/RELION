"""Add Test Data Factory dataset definitions and generated records."""
from alembic import op
import sqlalchemy as sa

revision = "0006_test_data_factory"
down_revision = "0005_evidence_source_path"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "test_data_sets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("framework", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("schema_json", sa.JSON(), nullable=False),
        sa.Column("target_record_count", sa.Integer(), nullable=False),
        sa.Column("record_count", sa.Integer(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "name", name="uq_test_data_set_project_name"),
        sa.CheckConstraint("target_record_count >= 1", name="ck_test_data_set_target_count_positive"),
    )
    op.create_index("ix_test_data_sets_project_id", "test_data_sets", ["project_id"])
    op.create_index("ix_test_data_sets_framework", "test_data_sets", ["framework"])
    op.create_index("ix_test_data_sets_status", "test_data_sets", ["status"])
    op.create_index("ix_test_data_set_project_status", "test_data_sets", ["project_id", "status"])

    op.create_table(
        "test_data_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("dataset_id", sa.Integer(), sa.ForeignKey("test_data_sets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("record_index", sa.Integer(), nullable=False),
        sa.Column("data_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("dataset_id", "record_index", name="uq_test_data_record_dataset_index"),
        sa.CheckConstraint("record_index >= 0", name="ck_test_data_record_index_nonnegative"),
    )
    op.create_index("ix_test_data_records_dataset_id", "test_data_records", ["dataset_id"])


def downgrade() -> None:
    op.drop_index("ix_test_data_records_dataset_id", table_name="test_data_records")
    op.drop_table("test_data_records")
    op.drop_index("ix_test_data_set_project_status", table_name="test_data_sets")
    op.drop_index("ix_test_data_sets_status", table_name="test_data_sets")
    op.drop_index("ix_test_data_sets_framework", table_name="test_data_sets")
    op.drop_index("ix_test_data_sets_project_id", table_name="test_data_sets")
    op.drop_table("test_data_sets")
