"""Tạo bảng push_device và thêm lựa chọn âm thanh của thông báo.

Revision ID: 0026
Revises: 0024
Create Date: 2026-12-24 14:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | Sequence[str] | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.add_column(
        "user",
        sa.Column(
            "plays_notification_sound", sa.Boolean(), server_default=sa.true(), nullable=False
        ),
    )
    op.create_table(
        "push_device",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id", BigIntegerId, sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "session_id",
            BigIntegerId,
            sa.ForeignKey("user_session.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("public_key", sa.String(length=100), nullable=False),
        sa.Column("auth_secret", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("session_id", name="push_device_session_id_key"),
        sa.UniqueConstraint("endpoint", name="push_device_endpoint_key"),
    )
    op.create_index("push_device_user_id_idx", "push_device", ["user_id"])


def downgrade() -> None:
    op.drop_index("push_device_user_id_idx", table_name="push_device")
    op.drop_table("push_device")
    op.drop_column("user", "plays_notification_sound")
