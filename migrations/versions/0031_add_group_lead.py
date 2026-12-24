"""Thêm cột trưởng nhóm được trao vai trò (#161).

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-24 17:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | Sequence[str] | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "group_membership",
        sa.Column("is_lead", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("group_membership", "is_lead")
