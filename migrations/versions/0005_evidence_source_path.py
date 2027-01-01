"""Retain original evidence archive paths for failure correlation."""
from alembic import op
import sqlalchemy as sa

revision = "0005_evidence_source_path"
down_revision = "0004_evidence_patterns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "evidence_artifacts",
        sa.Column("source_path", sa.String(length=1000), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("evidence_artifacts", "source_path")
