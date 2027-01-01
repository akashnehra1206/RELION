"""Add configurable repository evidence patterns."""
from alembic import op
import sqlalchemy as sa

revision = "0004_repository_evidence_patterns"
down_revision = "0003_execution_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "repository_integrations",
        sa.Column("evidence_patterns", sa.JSON(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("repository_integrations", "evidence_patterns")
