"""Add repository registry and discovery cursor."""
from alembic import op
import sqlalchemy as sa

revision = "0002_repo_integrations"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "repository_integrations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("repository", sa.String(200), nullable=False),
        sa.Column("project_slug", sa.String(120), nullable=False),
        sa.Column("framework", sa.String(80), nullable=False),
        sa.Column("source_type", sa.String(20), nullable=False),
        sa.Column("report_path", sa.String(500)),
        sa.Column("artifact_name", sa.String(200)),
        sa.Column("branch", sa.String(255), nullable=False, server_default="main"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_run_id", sa.Integer()),
        sa.Column("last_commit_sha", sa.String(40)),
        sa.Column("last_checked_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("repository", "source_type", name="uq_repo_integration_source"),
    )
    op.create_index("ix_repository_integrations_enabled", "repository_integrations", ["enabled"])


def downgrade() -> None:
    op.drop_index("ix_repository_integrations_enabled", table_name="repository_integrations")
    op.drop_table("repository_integrations")
