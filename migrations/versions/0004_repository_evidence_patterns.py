"""Add configurable repository evidence patterns."""
from alembic import op
import sqlalchemy as sa

# Keep revision identifiers within Alembic's default VARCHAR(32) version column.
revision = "0004_evidence_patterns"
down_revision = "0003_execution_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # MySQL does not allow a default value on JSON columns. Add the column
    # nullable, backfill existing integrations, then enforce NOT NULL.
    op.add_column(
        "repository_integrations",
        sa.Column("evidence_patterns", sa.JSON(), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE repository_integrations "
            "SET evidence_patterns = JSON_ARRAY() "
            "WHERE evidence_patterns IS NULL"
        )
    )
    op.alter_column(
        "repository_integrations",
        "evidence_patterns",
        existing_type=sa.JSON(),
        nullable=False,
    )


def downgrade() -> None:
    op.drop_column("repository_integrations", "evidence_patterns")
