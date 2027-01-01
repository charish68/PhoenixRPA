"""ensure execution_logs.healing_confidence exists

The previous migration was empty, so databases built only from
migrations are missing this column.

Revision ID: b7c2f4a91d03
Revises: aeedc429fef7
"""

from alembic import op
import sqlalchemy as sa


revision = "b7c2f4a91d03"
down_revision = "aeedc429fef7"
branch_labels = None
depends_on = None


def _has_column() -> bool:
    columns = sa.inspect(op.get_bind()).get_columns("execution_logs")
    return any(c["name"] == "healing_confidence" for c in columns)


def upgrade() -> None:
    if not _has_column():
        op.add_column(
            "execution_logs",
            sa.Column("healing_confidence", sa.Float(), nullable=True),
        )


def downgrade() -> None:
    if _has_column():
        op.drop_column("execution_logs", "healing_confidence")
