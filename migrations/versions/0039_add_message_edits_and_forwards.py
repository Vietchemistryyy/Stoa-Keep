"""Thêm lúc sửa tin và dấu tin được chuyển tiếp (#206).

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-25 15:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0039"
down_revision: str | Sequence[str] | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "group_message", sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "group_message",
        sa.Column("is_forwarded", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("group_message", "is_forwarded")
    op.drop_column("group_message", "edited_at")
