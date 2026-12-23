"""Tạo bảng login_attempt_counter (#81).

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-23 18:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "login_attempt_counter",
        sa.Column("key_hash", sa.LargeBinary(length=32), primary_key=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "login_attempt_counter_window_started_at_idx",
        "login_attempt_counter",
        ["window_started_at"],
    )


def downgrade() -> None:
    op.drop_index("login_attempt_counter_window_started_at_idx", table_name="login_attempt_counter")
    op.drop_table("login_attempt_counter")
