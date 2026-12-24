"""Thêm câu người dùng tự khắc lên cảnh nền (#148).

Revision ID: 0028
Revises: 0025
Create Date: 2026-12-24 16:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | Sequence[str] | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("user", sa.Column("own_inscription", sa.String(length=24), nullable=True))


def downgrade() -> None:
    op.drop_column("user", "own_inscription")
